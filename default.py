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
import os
import sys

import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

import util
import xbmcprovider
import xbmcutil
from provider import ResolveException

__addon__ = xbmcaddon.Addon()

sys.path.append(os.path.join(__addon__.getAddonInfo('path'), 'resources', 'lib'))
import mojevideo

HANDLE = int(sys.argv[1])


class MojevideoXBMCContentProvider(xbmcprovider.XBMCMultiResolverContentProvider):
    def run(self, params):
        try:
            return xbmcprovider.XBMCMultiResolverContentProvider.run(self, params)
        except ResolveException as e:
            self._handle_exc(e)
            xbmcplugin.endOfDirectory(HANDLE, False)

    def play(self, item):
        stream = self.resolve(item['url'])
        if not stream:
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            return
        xbmcplugin.setResolvedUrl(HANDLE, True, xbmcgui.ListItem(path=stream['url']))

    def do_search(self, what):
        if what in ('', '#'):
            what = xbmcgui.Dialog().input(xbmcutil.__lang__(30003)).strip()
            if not what:
                # canceled, do not save it to the search history
                xbmcplugin.endOfDirectory(HANDLE, False)
                return
        xbmcprovider.XBMCMultiResolverContentProvider.do_search(self, what)


xbmcplugin.setContent(HANDLE, 'movies')

settings = {key: __addon__.getSetting(key) for key in ('downloads', 'quality', 'keep-searches')}
provider = mojevideo.MojevideoContentProvider(tmp_dir=xbmcvfs.translatePath(__addon__.getAddonInfo('profile')))
MojevideoXBMCContentProvider(provider, settings, __addon__).run(util.params())
