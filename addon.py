# -*- coding: utf-8 -*-
# plugin for viewing pics on rouming.cz on kodi. browsing archive
# is currently not supported

import bs4
import html
import json
import re
import requests
import sys
import urllib.parse
import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

g_AddonHandle = int(sys.argv[1])
g_AddonPath = xbmcaddon.Addon().getAddonInfo('path')
g_AddonName = xbmcaddon.Addon().getAddonInfo('name')
g_Args_URL = sys.argv[0]
# by changing MASO_ENABLED to 1 you express your consent with
# terms specified at www.roumenovomaso.cz
# zmenou premennej MASO_ENABLED na hodnotu 1 vyjadrujete suhlas
# s podmienkami popisanymi na www.roumenovomaso.cz
MASO_ENABLED = 0
# categories of videos which are shown only if MASO_ENABLED is 1
MASO_CATEGORIES = ('Erotika', 'Porno', 'Maso')


def clean_title(title):
    # the website escapes some titles more than once
    while title != html.unescape(title):
        title = html.unescape(title)
    return ' '.join(title.split())


def url2img_url(url, site='roumen'):
    if site in 'roumen':
        base = 'https://www.rouming.cz'
    else:
        base = 'https://www.roumenovomaso.cz/'
    image_url = re.search(r'.*?file=(.*)', url).group(1)
    return '%s/upload/%s' % (base, image_url)


def add_dir(name, url):
    li = xbmcgui.ListItem(name)
    xbmcplugin.addDirectoryItem(handle=g_AddonHandle,
                                url=url,
                                listitem=li,
                                isFolder=True)


def toggle(path):
    if path == 'archived':
        return 'upload'
    else:
        return 'archived'


def get_object_id(key, kind='file'):
    if kind == 'gif':
        resp = requests.get('%s/roumingGIF.php' % base_url, params={'gif': key})
    elif kind == 'video':
        resp = requests.get('%s/roumingVideo.php' % base_url, params={'id': key})
    else:
        resp = requests.get('%s/roumingShow.php' % base_url, params={'file': key})
    m = re.search(r'roumingComments\.php\?object=(\d+)', resp.text)
    return m.group(1) if m else None


def fetch_comments(key, kind='file', object_id=None):
    object_id = object_id or get_object_id(key, kind)
    if not object_id:
        return None
    soup = bs4.BeautifulSoup(
        requests.get('%s/roumingComments.php' % base_url, params={'object': object_id}).text,
        features="html.parser")
    comments = []
    for header in soup.select('tr.roumingForum'):
        title_tds = header.select('td.roumingForumTitle')
        info_td = title_tds[1] if len(title_tds) > 1 else title_tds[0]
        font_tag = info_td.find('font')
        date = font_tag.get_text(strip=True).strip('()') if font_tag else ''
        a_tag = info_td.find('a')
        if a_tag:
            a_tag.extract()
        if font_tag:
            font_tag.extract()
        nick = info_td.get_text(strip=True).strip('()') or 'Anonym'
        message_row = header.find_next_sibling('tr')
        message_td = message_row.find('td', class_='roumingForumMessage') if message_row else None
        message = message_td.get_text(strip=True) if message_td else ''
        comments.append('%s (%s)\n%s' % (nick, date, message))
    return comments


def show_comments(key, kind='file'):
    comments = fetch_comments(key, kind)
    if not comments:
        xbmcgui.Dialog().notification(g_AddonName, 'Žiadne komentáre', xbmcgui.NOTIFICATION_INFO)
        return
    xbmcgui.Dialog().textviewer('Komentáre: %s' % key, '\n\n'.join(comments))


def add_comments_context(li, key, kind='file'):
    url = '%s?%s' % (g_Args_URL, 'comments' + kind[0] + urllib.parse.quote(key, safe=''))
    li.addContextMenuItems([('Komentáre', 'RunPlugin(%s)' % url)])


def add_pictures(mode, pictures):
    # the viewer needs the whole list to be able to move to other pictures
    xbmcgui.Window(10000).setProperty('rouming.' + mode, json.dumps(pictures))
    for picture in pictures:
        li = xbmcgui.ListItem(picture['title'])
        if picture.get('video'):
            li.setArt({'icon': 'DefaultVideo.png'})
        else:
            li.setArt({'thumb': picture['url'], 'icon': 'DefaultPicture.png'})
        add_comments_context(li, picture['file'], kind=picture.get('kind', 'file'))
        xbmcplugin.addDirectoryItem(handle=g_AddonHandle,
                                    url='%s?view%s/%s' % (g_Args_URL, mode,
                                                          urllib.parse.quote(picture['url'], safe='')),
                                    listitem=li,
                                    isFolder=False)


def view_picture(mode, url):
    import viewer
    pictures = json.loads(xbmcgui.Window(10000).getProperty('rouming.' + mode) or '[]')
    index = [i for i, picture in enumerate(pictures) if picture['url'] == url]
    if not index:
        # opened from favourites
        name = url.split('/')[-1]
        pictures = [{'title': urllib.parse.unquote(name).rsplit('.', 1)[0].replace('_', ' '),
                     'url': url, 'file': name, 'video': mode.startswith('gifs')}]
    viewer.show(g_AddonPath, pictures, index[0] if index else 0,
                lambda picture: fetch_comments(picture['file'], picture.get('kind', 'file'), picture.get('object')),
                show_comments=xbmcaddon.Addon().getSettingBool('show_comments'))


def add_page_dir(name, prefix, page):
    add_dir('[COLOR yellow]%s[/COLOR]' % name, '%s?%s%s' % (g_Args_URL, prefix, page))


def list_videos(page):
    soup = bs4.BeautifulSoup(
        requests.get('%s/roumingVideoList.php' % base_url, params={'page': page}).text,
        features="html.parser")
    for row in soup.select('tr'):
        cells = row.find_all('td', recursive=False)
        link = cells[0].find('a', href=re.compile(r'^roumingVideo\.php\?id=\d+')) if len(cells) > 3 else None
        if not link:
            continue
        category = cells[3].get_text(strip=True)
        if category in MASO_CATEGORIES and not MASO_ENABLED:
            continue
        video_id = re.search(r'id=(\d+)', link['href']).group(1)
        title = clean_title(link.get_text())
        li = xbmcgui.ListItem(title)
        li.setInfo(type="video", infoLabels={'title': title,
                                             'genre': category,
                                             'plot': '%s\n%s' % (category, cells[2].get_text(strip=True))})
        li.setProperty('IsPlayable', 'true')
        add_comments_context(li, video_id, kind='video')
        xbmcplugin.addDirectoryItem(handle=g_AddonHandle,
                                    url='%s?%s%s' % (g_Args_URL, 'playvideo', video_id),
                                    listitem=li,
                                    isFolder=False)
    if soup.find('a', href=re.compile(r'[?&]page=%d$' % (page + 1))):
        add_page_dir('>> Next page', 'videos', page + 1)
    if page > 1:
        add_page_dir('<< Previous page', 'videos', page - 1)


def is_blocked(youtube_id):
    # the YouTube addon does not always say why nothing is played
    client = {'clientName': 'ANDROID', 'clientVersion': '20.10.38', 'androidSdkVersion': 30, 'hl': 'en'}
    try:
        status = requests.post('https://www.youtube.com/youtubei/v1/player',
                               json={'videoId': youtube_id, 'context': {'client': client}},
                               timeout=8).json()['playabilityStatus']
        return (status['status'] in ('UNPLAYABLE', 'ERROR')
                and 'try again' not in str(status.get('reason')).lower())
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return False


def play_video(video_id):
    page = requests.get('%s/roumingVideo.php' % base_url, params={'id': video_id}).text
    m = re.search(r'<iframe[^>]+src="[^"]*youtube(?:-nocookie)?\.com/embed/([\w-]{11})', page)
    if not m or is_blocked(m.group(1)):
        xbmcgui.Dialog().notification(g_AddonName, 'Video nie je dostupné', xbmcgui.NOTIFICATION_INFO)
        xbmcplugin.setResolvedUrl(g_AddonHandle, False, xbmcgui.ListItem())
        return
    li = xbmcgui.ListItem(path='plugin://plugin.video.youtube/play/?video_id=%s' % m.group(1))
    xbmcplugin.setResolvedUrl(g_AddonHandle, True, li)


# main()
base_url = 'https://www.rouming.cz'
maso_url = 'https://www.roumenovomaso.cz/?agree=on'
intervals = ('today', 'week', 'month')
if len(sys.argv) > 2:
    mode = sys.argv[2][1:]
else:
    mode = None

print('Current mode: %s' % mode)

if not mode:
    add_dir('[COLOR red]GIFník[/COLOR]', '%s?%s' % (g_Args_URL, 'gifs1'))
    add_dir('[COLOR red]Videjník[/COLOR]', '%s?%s' % (g_Args_URL, 'videos1'))
    if MASO_ENABLED:
        add_dir('[COLOR red]MASO[/COLOR]', '%s?%s' % (g_Args_URL, 'maso'))
    add_dir('[COLOR yellow]Best of today[/COLOR]', '%s?%s' % (g_Args_URL, 'today'))
    add_dir('[COLOR yellow]Best of week[/COLOR]', '%s?%s' % (g_Args_URL, 'week'))
    add_dir('[COLOR yellow]Best of month[/COLOR]', '%s?%s' % (g_Args_URL, 'month'))

if mode in intervals:
    soup = bs4.BeautifulSoup(requests.post(f'{base_url}/roumingListTop.php', {'interval': intervals.index(mode)+1}).text, features="html.parser")
    pictures = []
    for title, jpg in [(x.text, x['href']) for x in soup.select('td > a') if 'roumingShow.php' in x['href']]:
        jpg = re.match(r'roumingShow.php\?file=(.*)', jpg).group(1)
        if mode == 'month':
            path = 'archived'
        else:
            path = 'upload'

        url = 'https://www.rouming.cz/%s/%s' % (path, jpg)
        if requests.get(url).status_code != 200:
            path = toggle(path)
        pictures.append({'title': clean_title(title), 'file': jpg,
                         'url': 'https://www.rouming.cz/%s/%s' % (path, jpg)})
    add_pictures(mode, pictures)
    xbmcplugin.endOfDirectory(g_AddonHandle)
elif mode.startswith('videos'):
    list_videos(int(mode[len('videos'):]))
    xbmcplugin.endOfDirectory(g_AddonHandle)
elif mode.startswith('playvideo'):
    play_video(mode[len('playvideo'):])
elif mode.startswith('gifs'):
    page = int(mode.replace('gifs', ''))
    soup = requests.post(f'{base_url}/roumingGIFList.php', {'page': page, 'submited': 1})
    print(f'page: {page}')
    urls = re.findall(r'(?:<source src="([^"]+\.(?:webm|mp4))".*?</video>|img src=\'([^  \']+)\')',
                      soup.text,
                      re.S)
    urls = [''.join(x) for x in urls]
    titles = re.findall(r'(?:<video .+?title="([^"]*)")|(?:alt=\'([^\']+)\')',
                        soup.text)
    print(urls, titles)
    titles = [clean_title(''.join(x)) for x in titles]
    gif_ids = re.findall(r'<a name="(\d+)"></a>', soup.text)
    pictures = []
    for title, url, gif_id in zip(titles, urls, gif_ids):
        if '.gif' in url.split('/')[-1]:
            title += ' (GIF)'
        pictures.append({'title': title, 'url': url, 'file': gif_id, 'kind': 'gif', 'video': True})
    add_pictures(mode, pictures)
    li = xbmcgui.ListItem('[COLOR yellow]>> Next page[/COLOR]')
    xbmcplugin.addDirectoryItem(handle=g_AddonHandle,
                                url='%s?%s%s' % (g_Args_URL,
                                                 'gifs',
                                                 page+1),
                                listitem=li,
                                isFolder=True)
    if page > 1:
        li = xbmcgui.ListItem('[COLOR yellow]<< Previous page[/COLOR]')
        xbmcplugin.addDirectoryItem(handle=g_AddonHandle,
                                    url='%s?%s%s' % (g_Args_URL,
                                                     'gifs',
                                                     page-1),
                                    listitem=li,
                                    isFolder=True)
    xbmcplugin.endOfDirectory(g_AddonHandle)
elif mode.startswith('maso'):
    soup = bs4.BeautifulSoup(requests.get(maso_url).text, features="html.parser")
    for img in soup.select('.masoList')[0].findAll('td', attrs={'align': None}):
        print(img)
        if not img.a:
            continue
        print(img)
        li = xbmcgui.ListItem(clean_title(img.a.text))
        li.setInfo(type="image", infoLabels={})
        xbmcplugin.addDirectoryItem(handle=g_AddonHandle,
                                    url=url2img_url(img.a['href'],
                                                    site='maso'),
                                    listitem=li,
                                    isFolder=False)
    xbmcplugin.endOfDirectory(g_AddonHandle)
elif mode.startswith('view'):
    list_mode, _, url = mode[len('view'):].partition('/')
    view_picture(list_mode, urllib.parse.unquote(url))
elif mode.startswith('comments'):
    rest = mode[len('comments'):]
    kind = {'g': 'gif', 'v': 'video'}.get(rest[0], 'file')
    show_comments(urllib.parse.unquote(rest[1:]), kind=kind)
else:
    data = bs4.BeautifulSoup(requests.get(base_url).text, features="html.parser")
    pictures = []
    for img in data.select('.roumingList .mw700 table')[0].select('td[width]'):
        link = img.parent.find('a', href=re.compile(r'roumingComments\.php\?object=\d+'))
        pictures.append({'title': clean_title(img.a.text),
                         'file': re.search(r'.*?file=(.*)', img.a['href']).group(1),
                         'url': url2img_url(img.a['href']),
                         'object': link and re.search(r'object=(\d+)', link['href']).group(1)})
    add_pictures('', pictures)
    xbmcplugin.endOfDirectory(g_AddonHandle)
