# -*- coding: utf-8 -*-
# viewer showing the title and the comments next to the picture or video

import threading

import xbmc
import xbmcgui
import xbmcvfs

IMAGE, IMAGE_WIDE, TITLE, COMMENTS, SCROLLBAR = 100, 101, 102, 103, 104
BUTTON_PREVIOUS, BUTTON_NEXT, BUTTON_PANEL = 200, 201, 202

ACTIONS_PREVIOUS = (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_PREV_ITEM, xbmcgui.ACTION_PREV_PICTURE)
ACTIONS_NEXT = (xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_NEXT_ITEM, xbmcgui.ACTION_NEXT_PICTURE)
ACTIONS_UP = (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_PAGE_UP, xbmcgui.ACTION_MOUSE_WHEEL_UP)
ACTIONS_DOWN = (xbmcgui.ACTION_MOVE_DOWN, xbmcgui.ACTION_PAGE_DOWN, xbmcgui.ACTION_MOUSE_WHEEL_DOWN)
ACTIONS_CLOSE = (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_STOP,
                 xbmcgui.ACTION_MOUSE_RIGHT_CLICK)
ACTIONS_PLAY = (xbmcgui.ACTION_PAUSE, xbmcgui.ACTION_PLAYER_PLAY, xbmcgui.ACTION_PLAYER_PLAYPAUSE)
ACTIONS_PANEL = (xbmcgui.ACTION_SHOW_INFO, xbmcgui.ACTION_CONTEXT_MENU)
ACTIONS_MOUSE = range(100, 109)

SLIDESHOW_SECONDS = 10
TEMP = 'special://temp/rouming/'


class Player(xbmc.Player):
    # plays short videos in the window of the viewer again and again
    def __init__(self):
        super().__init__()
        self.picture = None
        self.started = False

    def start(self, picture):
        self.picture = picture
        # the end of the previous video must not be taken for the end of this one
        self.started = False
        li = xbmcgui.ListItem(picture['title'], path=picture.get('copy', picture['url']))
        li.setInfo(type='video', infoLabels={'title': picture['title']})
        self.play(picture.get('copy', picture['url']), li, True)

    def download(self, picture, number):
        # to not load the video from the website again with every repetition
        copy = '%s%d-%s' % (TEMP, number, picture['url'].split('/')[-1])
        if 'copy' not in picture and xbmcvfs.copy(picture['url'], copy):
            picture['copy'] = copy

    def finish(self):
        if self.picture:
            self.picture = None
            self.stop()

    def onAVStarted(self):
        self.started = True

    def onPlayBackEnded(self):
        if self.picture and self.started:
            self.start(self.picture)


class Viewer(xbmcgui.WindowXMLDialog):
    # pictures is a list of dicts with title, url, video (True for videos) and whatever
    # get_comments(picture) needs
    def setup(self, pictures, index, get_comments):
        self.pictures = pictures
        self.index = index
        self.get_comments = get_comments
        self.comments = {}
        self.closed = threading.Event()
        self.changed = threading.Event()
        self.playing = False
        self.panel = True
        self.player = Player()

    def onInit(self):
        self.show_picture()
        threading.Thread(target=self.load, daemon=True).start()
        threading.Thread(target=self.slideshow, daemon=True).start()

    def show_picture(self):
        picture = self.pictures[self.index]
        self.player.finish()
        self.setProperty('video', '1' if picture.get('video') else '')
        for control in (IMAGE, IMAGE_WIDE):
            self.getControl(control).setImage('' if picture.get('video') else picture['url'])
        self.show_title()
        self.show_comments()
        self.changed.set()

    def show_title(self):
        self.getControl(TITLE).setLabel('%s  [COLOR grey]%d/%d%s[/COLOR]' % (
            self.pictures[self.index]['title'], self.index + 1, len(self.pictures),
            '  >' if self.playing else ''))

    def show_comments(self):
        self.getControl(COMMENTS).setText(self.comments.get(self.index, 'Načítavam komentáre...'))

    def load(self):
        while not self.closed.is_set():
            self.changed.wait()
            self.changed.clear()
            # do not load videos and comments of pictures which are only skipped
            if self.closed.wait(0.4):
                return
            index = self.index
            if self.changed.is_set():
                continue
            if self.pictures[index].get('video'):
                self.player.start(self.pictures[index])
                threading.Thread(target=self.player.download, args=(self.pictures[index], index), daemon=True).start()
            if index in self.comments:
                continue
            try:
                comments = self.get_comments(self.pictures[index])
                text = '\n\n'.join(comments or []) or 'Žiadne komentáre'
            except Exception as e:
                xbmc.log('rouming: comments: %r' % e, xbmc.LOGERROR)
                text = 'Komentáre sa nepodarilo načítať'
            self.comments[index] = text
            if index == self.index and not self.closed.is_set():
                self.show_comments()

    def slideshow(self):
        waited = 0
        index = self.index
        while not self.closed.wait(0.5):
            waited = waited + 0.5 if self.playing and index == self.index else 0
            index = self.index
            if waited >= SLIDESHOW_SECONDS:
                self.move(1)

    def move(self, step):
        self.index = (self.index + step) % len(self.pictures)
        self.show_picture()

    def onClick(self, control):
        if control == BUTTON_PREVIOUS:
            self.move(-1)
        elif control == BUTTON_NEXT:
            self.move(1)
        elif control == BUTTON_PANEL:
            self.toggle_panel()

    def toggle_panel(self):
        self.panel = not self.panel
        self.setProperty('panel', '' if self.panel else 'hidden')

    def onAction(self, action):
        action = action.getId()
        if action not in ACTIONS_MOUSE:
            # the mouse moves the focus to the picture, OK on the remote is for the panel
            self.setFocusId(BUTTON_PANEL)
        if action in ACTIONS_CLOSE:
            self.closed.set()
            self.changed.set()
            self.player.finish()
            self.close()
        elif action in ACTIONS_PREVIOUS:
            self.move(-1)
        elif action in ACTIONS_NEXT:
            self.move(1)
        elif action in ACTIONS_UP:
            xbmc.executebuiltin('PageUp(%d)' % SCROLLBAR)
        elif action in ACTIONS_DOWN:
            xbmc.executebuiltin('PageDown(%d)' % SCROLLBAR)
        elif action in ACTIONS_PLAY:
            # videos are paused by Kodi
            if not self.pictures[self.index].get('video'):
                self.playing = not self.playing
                self.show_title()
        elif action in ACTIONS_PANEL:
            self.toggle_panel()


def show(addon_path, pictures, index, get_comments):
    xbmcvfs.rmdir(TEMP, True)
    xbmcvfs.mkdirs(TEMP)
    viewer = Viewer('rouming-viewer.xml', addon_path, 'Default', '1080i')
    viewer.setup(pictures, index, get_comments)
    viewer.doModal()
    xbmcvfs.rmdir(TEMP, True)
    del viewer
