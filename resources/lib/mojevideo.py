# -*- coding: UTF-8 -*-
# /*
# *
# *  This Program is free software; you can redistribute it and/or modify
# *  it under the terms of the GNU General Public License as published by
# *  the Free Software Foundation; either version 2, or (at your option)
# *  any later version.
# *
# *  This Program is distributed in the hope that it will be useful,
# *  but WITHOUT ANY WARRANTY; without even the implied warranty of
# *  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# *  GNU General Public License for more details.
# *
# *  You should have received a copy of the GNU General Public License
# *  along with this program; see the file COPYING.  If not, write to
# *  the Free Software Foundation, 675 Mass Ave, Cambridge, MA 02139, USA.
# *  http://www.gnu.org/copyleft/gpl.html
# *
# */

import html
import http.client
import http.cookiejar
import re
import urllib.error
import urllib.parse
import urllib.request

import xbmcaddon
import xbmcgui
from bs4 import BeautifulSoup

from provider import ContentProvider
from provider import ResolveException


__addon__ = xbmcaddon.Addon()
__language__ = __addon__.getLocalizedString

USER_AGENT = 'Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0'
TIMEOUT = 20

# the host and suffixes (in the order of vHash) are hardcoded in https://www.mojevideo.sk/v.js,
# see vU, vPa and vFa
STREAM_URL = 'https://cache01.mojevideo.sk/securevideos69/%s%s?md5=%s&expires=%s'
QUALITIES = [('.mp4', 480), ('_lq.mp4', 360), ('_hd.mp4', 720), ('_fhd.mp4', 1080), ('_2k.mp4', 1440), ('_4k.webm', 2160)]

TOP_LISTS = [(30061, '/najlepsie/'), (30062, '/najoblubenejsie/'),
             (30063, '/najpozeranejsie/'), (30064, '/najdiskutovanejsie/')]

# newest and top lists, search results, categories
VIDEOS = '#browsing_main > li, #search_main > li, .b_res'


class MojevideoException(ResolveException):
    """stream.resolver reads the text from the `message` attribute"""

    def __init__(self, message):
        ResolveException.__init__(self, message)
        self.message = message


class MojevideoContentProvider(ContentProvider):
    def __init__(self, username=None, password=None, filter=None,
                 tmp_dir='/tmp'):
        ContentProvider.__init__(self, 'mojevideo.sk',
                                 'https://www.mojevideo.sk',
                                 username, password, filter, tmp_dir)
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        # actions from the context menu and the root directory
        self.actions = {'newest': self.list_videos,
                        'related': self.list_related,
                        'comments': self.show_comments,
                        'show_plot': self.show_plot}

    def capabilities(self):
        return ['categories', 'resolve', 'search']

    def _url(self, url):
        return urllib.parse.urljoin(self.base_url, url)

    def _request(self, url):
        # links on the site contain unescaped characters, e.g. /srch/žena/
        url = urllib.parse.quote(self._url(url), safe='/:?=&()')
        self.info('request: ' + url)
        request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        try:
            with self.opener.open(request, timeout=TIMEOUT) as response:
                return response.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            self.error('%s: %s' % (url, e))
            raise MojevideoException(__language__(30066 if e.code == 404 else 30067))
        except (OSError, http.client.HTTPException) as e:
            self.error('%s: %s' % (url, e))
            raise MojevideoException(__language__(30067))

    def _soup(self, url):
        return BeautifulSoup(self._request(url), 'html.parser')

    def list(self, url):
        action = re.match('#([a-z_]+)#(.*)', url)
        if action:
            return self.actions[action.group(1)](action.group(2))
        return self.list_videos(url)

    def search(self, keyword):
        # the site does not support these characters
        keyword = re.sub(r'[/\\?#&]+', ' ', keyword).strip()
        if not keyword:
            return []
        return self.list_videos('/srch/%s/' % keyword)

    def categories(self):
        result = [self.dir_item(url='#newest#', type='new')]
        for label, url in TOP_LISTS:
            result.append(self.dir_item(__language__(label), url))
        for link in self._soup('/kategorie/').select('#cat a[href^="/"]'):
            result.append(self.dir_item(link['title'], link['href']))
        if self._over18():
            result.append(self.dir_item('erotika', '/erotika/'))
        return result

    def list_videos(self, url):
        soup = self._soup(url)
        result = []
        for element in soup.select(VIDEOS):
            item = self._video(element)
            if item:
                self._filter(result, item)
        for item_type, title, text in (('next', 'nasledujúca strana', 'Ďalej'), ('prev', 'predošlá strana', 'Späť')):
            link = soup.find('a', title=title) or soup.find('a', string=text)
            if link:
                result.append(self.dir_item(url=link['href'], type=item_type))
        return result

    def list_related(self, url):
        result = []
        for element in self._soup(url).select('#video_sim li'):
            item = self._video(element)
            if item:
                self._filter(result, item)
        return result

    def _over18(self):
        return __addon__.getSetting('over18') == 'true'

    def _video(self, element):
        """Returns None if the element is not a video or it should be hidden"""
        link = element.select_one('a[href^="/video/"]')
        img = element.select_one('img[alt]')
        if not (link and img):
            return None
        # images of adult videos have an id, the site covers them by a script
        if img.get('id', '').startswith('im') and not self._over18():
            return None

        item = self.video_item(link['href'], self._url(img['src']))
        item['title'] = html.unescape(img['alt'])
        duration = element.select_one('.imfl > span, .b_im > div')
        if duration:
            item['duration'] = self._seconds(duration.get_text())
        plot = element.select_one('p.c')
        if plot:
            item['plot'] = self._text(plot)

        item['menu'] = {'$30060': {'list': '#related#' + item['url'], 'action-type': 'list'}}
        author = element.select_one('a[href^="/u/"]')
        if author:
            item['menu']['$30065'] = {'list': author['href'], 'action-type': 'list'}
        item['menu']['$30068'] = {'list': '#comments#' + item['url'], 'action-type': 'show_comments'}
        item['menu']['$30069'] = {'list': '#show_plot#' + item['url'], 'action-type': 'show_plot'}
        return item

    def _text(self, element):
        # some entities are escaped twice
        return html.unescape(element.get_text()).replace('\r', '').strip()

    def _seconds(self, duration):
        """Converts [hh:]mm:ss, returns 0 for anything else"""
        if not re.match(r'\s*\d+(:\d+){1,2}\s*$', duration):
            return 0
        seconds = 0
        for part in duration.split(':'):
            seconds = seconds * 60 + int(part)
        return seconds

    def show_comments(self, url):
        token = re.search(r"\bfa='([^']+)'", self._request(url))
        if not token:
            raise MojevideoException(__language__(30066))
        comments = []
        for comment in self._soup('/f_xmlhttp.php?p=' + token.group(1)).select('.tp'):
            header = comment.find_previous_sibling('div', class_='hdiv')
            # every level of replies is wrapped in a bordered div
            indent = '    ' * len(comment.find_parents('div', style=re.compile('^border-width')))
            comments.append('{0}[B]{1}[/B] {2}\n{0}{3}\n'.format(
                indent, self._text(header.a), self._text(header.span), self._text(comment)))
        xbmcgui.Dialog().textviewer(__language__(30068), '\n'.join(comments) or __language__(30071))
        return []

    def show_plot(self, url):
        plot = self._soup(url).select_one('#video-comment > p')
        xbmcgui.Dialog().textviewer(__language__(30069), self._text(plot) if plot else __language__(30072))
        return []

    def resolve(self, item, captcha_cb=None, select_cb=None):
        url = self._url(item['url'])
        data = self._request(url)

        # a removed video redirects to the search page
        video_id = re.search(r"\bvId='?([0-9]+)", data) or re.search(r"\bv36='?([0-9]+)", data)
        expires = re.search(r"\bvEx='?([0-9]+)", data)
        hashes = re.search(r"\bvHash=\[([^]]+)\]", data)
        if not (video_id and expires and hashes):
            raise MojevideoException(__language__(30066))

        result = []
        for (suffix, quality), hash_value in zip(QUALITIES, re.findall(r"'([^']*)'", hashes.group(1))):
            if not hash_value:
                continue
            stream = self.video_item(STREAM_URL % (video_id.group(1), suffix, hash_value, expires.group(1)),
                                     quality='%dp' % quality)
            stream['title'] = 'mojevideo.sk'
            # streams with the same surl are qualities of one video
            stream['surl'] = url
            result.append(stream)
        if not result:
            raise MojevideoException(__language__(30066))
        # best quality first, stream.resolver relies on the order
        result.sort(key=lambda i: int(i['quality'][:-1]), reverse=True)
        return select_cb(result) if select_cb else result
