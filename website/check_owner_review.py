"""Owner-review evidence, offline, headless Microsoft Edge, against the CSP preview.

python website/check_owner_review.py [--site http://127.0.0.1:18788] [--out website/.review/owner]
No external request is allowed. The 5,000-sheet counter is observed in real time; no processing job runs.
"""
import argparse
import json
import math
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
PAGES = ['', 'features/', 'how-it-works/', 'pricing/', 'download/', 'about/', 'contact/',
         'privacy/', 'terms/', 'refund/', 'activate/', 'open-source/', 'missing-page']

def contrast(a,b):
    def lum(rgb):
        v = [c/255 for c in rgb]
        return sum((c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4)*w for c,w in zip(v,(.2126,.7152,.0722)))
    a,b = sorted([lum(a),lum(b)])
    return (b+.05)/(a+.05)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--site', default='http://127.0.0.1:18788')
    parser.add_argument('--out', type=Path, default=ROOT/'website/.review/owner')
    parser.add_argument('--layout-only', action='store_true', help='Fast layout/screenshot pass before full interaction checks')
    parser.add_argument('--media-only', action='store_true', help='Refresh screenshots and video checks after asset-only changes')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    site = args.site.rstrip('/')
    origin = urlsplit(site).netloc
    results = {'browser': 'headless msedge', 'pages': [], 'videos': [], 'hero': [], 'contrast': [], 'interactions': [], 'posters': [], 'speedPanels': [], 'tiles': [], 'errors': []}
    def local_only(route):
        if urlsplit(route.request.url).netloc == origin: route.continue_()
        else: route.abort()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True)
        results['version'] = browser.version
        for width,height in [(1366,900),(390,844)]:
            for theme in ['dark','light']:
                ctx = browser.new_context(viewport={'width':width,'height':height}, reduced_motion='no-preference')
                ctx.route('**/*', local_only)
                page = ctx.new_page()
                page.on('pageerror', lambda error: results['errors'].append(str(error)))
                page.goto(site+'/', wait_until='networkidle')
                assert page.locator('html').get_attribute('data-theme') == 'dark'
                if theme == 'light': page.locator('[data-theme-toggle]').click()
                page.reload(wait_until='networkidle')
                expect(page.locator('html')).to_have_attribute('data-theme',theme)
                expect(page.locator('[data-theme-toggle]')).to_have_attribute('aria-pressed', str(theme=='light').lower())
                # Both previews exist before scrolling or making a media request.
                assert page.locator('video').evaluate_all('(els)=>els.every(v=>v.poster && !v.controls && v.paused)')
                assert page.locator('[data-clip-poster]').evaluate_all('(els)=>els.every(e=>!e.hidden && e.complete && e.naturalWidth>0)')
                for route in PAGES:
                    page.goto(site+'/'+route,wait_until='networkidle')
                    expect(page.locator('html')).to_have_attribute('data-theme',theme)
                    expect(page.locator('h1')).to_have_count(1)
                    # Load every lazy image; reveal the whole page before capturing it.
                    page.evaluate("""async () => {
                      document.querySelectorAll('.reveal').forEach(el => el.classList.add('in'));
                      for (const img of document.images) { img.loading='eager'; await img.decode().catch(()=>{}); }
                    }""")
                    page.wait_for_timeout(850)
                    assert page.evaluate('document.documentElement.scrollWidth') <= width, (route,width,theme)
                    assert page.locator('img').evaluate_all('(images)=>images.every(img=>img.complete && img.naturalWidth>0)'), route
                    name = '404' if route=='missing-page' else route.strip('/') or 'home'
                    if name == 'activate':
                        expect(page.locator('#activation-form')).to_be_hidden()
                    stem = f'{name}-{width}-{theme}'
                    page.screenshot(path=str(args.out/(stem+'.png')),full_page=True)
                    page.screenshot(path=str(args.out/('viewport-'+stem+'.png')))
                    # Headings, body, muted copy, links, buttons and notices in each palette.
                    if name=='home':
                        pairs = page.evaluate("""() => {
                          const color = key => {const e=document.createElement('span'); e.style.color=`var(${key})`;
                            document.body.append(e); const c=getComputedStyle(e).color.match(/[\\d.]+/g).slice(0,3).map(Number);e.remove();return c;};
                          return [['ink','--ink','--bg'],['secondary','--ink-2','--bg'],['muted','--ink-3','--bg'],
                            ['surface muted','--ink-3','--surface-2'],['links','--teal-text','--surface'],
                            ['button','--on-teal','--teal'],['selected field','--ink','--teal-soft'],
                            ['warning','--amber','--amber-soft'],['bed copy','--ink-3','--bed'],
                            ['speed note','--band-ink-2','--band']]
                            .map(([label,fg,bg])=>({label,fg:color(fg),bg:color(bg)}));
                        }""")
                        for pair in pairs:
                            ratio = contrast(pair['fg'],pair['bg'])
                            assert ratio >= 4.5,(theme,pair,ratio)
                            results['contrast'].append(dict(theme=theme,**pair,ratio=round(ratio,2)))
                    for index in range(page.locator('video').count()):
                        video = page.locator('video').nth(index)
                        video.scroll_into_view_if_needed()
                        page.wait_for_timeout(700)
                        video.evaluate('(v)=>{v.currentTime=0;v.muted=true;v.play().catch(()=>{})}')
                        page.wait_for_function('(i)=>document.querySelectorAll("video")[i].currentTime>1.5',arg=index,timeout=20000)
                        assert video.evaluate('(v)=>!v.error && v.videoWidth>0')
                        results['videos'].append(dict(page=name,width=width,theme=theme,clip=video.get_attribute('data-clip'),src=video.evaluate('(v)=>v.currentSrc')))
                        video.evaluate('(v)=>v.pause()')
                    results['pages'].append(dict(page=name,width=width,theme=theme,horizontalScroll=False))
                if args.layout_only:
                    ctx.close()
                    print(f'PASS layout {width} {theme}',flush=True)
                    continue
                # Home interactions, in every viewport and theme.
                page.goto(site+'/',wait_until='networkidle')
                for index, link in enumerate(page.locator('[data-speed-open]').all()):
                    link.click()
                    dialog = page.locator('#timed-pc')
                    expect(dialog).to_be_visible()
                    details = dialog.inner_text()
                    for phrase in ['20 cores / 28 threads', '64 GB', 'Windows 11 Pro', '26200',
                                   '100 questions', 'no barcode or handwriting boxes', '5,000 copies per run, 3 runs',
                                   '27 (Maximum)', '12 processes × 2 threads', 'Start-up and Excel export included',
                                   '13 October 2026', 'Sheets with barcodes or handwriting boxes take a little longer.']:
                        assert phrase in details, phrase
                    assert dialog.evaluate('(d)=>d.scrollWidth<=d.clientWidth')
                    expect(dialog.locator('[data-speed-close]')).to_be_focused()
                    page.keyboard.press('Tab')
                    expect(dialog.locator('a')).to_be_focused()
                    page.keyboard.press('Tab')
                    expect(dialog.locator('[data-speed-close]')).to_be_focused()
                    page.screenshot(path=str(args.out/f'speed-panel-{index}-{width}-{theme}.png'))
                    page.keyboard.press('Escape')
                    expect(dialog).to_be_hidden()
                    expect(link).to_be_focused()
                    results['speedPanels'].append(dict(width=width,theme=theme,opener=index,keyboard=True))
                for index, tile in enumerate(page.locator('.read-tile').all()):
                    tile.scroll_into_view_if_needed()
                    img = tile.locator('img')
                    expected_file = 'read-barcode' if index==0 else 'read-roll'
                    assert expected_file in img.evaluate('(e)=>e.currentSrc')
                    assert img.evaluate('(e)=>e.complete && e.naturalWidth>0')
                    page.wait_for_timeout(500)
                    tile.screenshot(path=str(args.out/f'tile-{index}-{width}-{theme}.png'))
                    results['tiles'].append(dict(width=width,theme=theme,tile=index,src=img.evaluate('(e)=>e.currentSrc')))
                if not args.media_only:
                    for link in page.locator('.home-index a').all():
                        link.click()
                        target = link.get_attribute('href')
                        expect(link).to_have_attribute('aria-current','location',timeout=5000)
                        page.wait_for_function('(id)=>Math.abs(document.querySelector(id).getBoundingClientRect().top-144)<32',arg=target)
                    run = page.locator('[data-detect-run]')
                    run.click()
                    expect(page.locator('[data-detect-hint]')).to_be_visible()
                    assert page.locator('[data-found].on').count()==0
                    fields = page.locator('[data-found-item]')
                    for index,button in enumerate(fields.all()):
                        if index==0: button.focus(); page.keyboard.press('Enter')
                        else: button.click()
                        expect(button).to_have_attribute('aria-pressed','true')
                        assert page.locator('[data-found].on').count()==1
                        assert page.locator(f'[data-found="{index}"].on').count()==1
                        assert fields.evaluate_all('(els)=>els.filter(e=>e.getAttribute("aria-pressed")==="true").length')==1
                    page.wait_for_timeout(700)
                    page.locator('[data-detect]').screenshot(path=str(args.out/f'fields-{width}-{theme}.png'))
                    hint = page.locator('[data-analysis-hint]')
                    page.locator('[data-open]').first.scroll_into_view_if_needed()
                    expect(hint).to_be_visible()
                    page.locator('[data-open]').first.click()
                    expect(hint).to_be_hidden()
                    tabs = page.locator('dialog .segmented')
                    assert tabs.evaluate('(el)=>getComputedStyle(el,"::before").animationName')=='tab-orbit'
                    assert tabs.evaluate('(el)=>getComputedStyle(el,"::before").animationDuration')=='7s'
                    for view in ['sheet','report','answers']:
                        page.locator(f'dialog [data-view="{view}"]').click()
                        expect(page.locator(f'dialog [data-panel="{view}"]')).to_be_visible()
                    page.wait_for_timeout(1200)
                    page.screenshot(path=str(args.out/f'analysis-{width}-{theme}.png'))
                    page.locator('[data-close]').click()
                    expect(page.locator('[data-analysis]')).not_to_be_visible()
                # Every designer clip, with the selected responsive encode, advances in Edge.
                for tab in page.locator('[data-clip-name]').all():
                    tab.click()
                    video = page.locator('[data-designer] video')
                    video.scroll_into_view_if_needed()
                    page.wait_for_timeout(700)
                    video.evaluate('(v)=>{v.currentTime=0;v.play().catch(()=>{})}')
                    page.wait_for_function('()=>document.querySelector("[data-designer] video").currentTime>1.5',timeout=20000)
                    assert video.evaluate('(v)=>!v.error && v.videoWidth>0')
                    results['videos'].append(dict(page='home',width=width,theme=theme,clip=tab.get_attribute('data-clip-name'),src=video.evaluate('(v)=>v.currentSrc')))
                # Check all shipped sources, including MP4 fallbacks, on both responsive sizes.
                video = page.locator('[data-designer] video')
                sources = page.locator('[data-clip-name]').evaluate_all("""(tabs)=>tabs.flatMap(t=>innerWidth<=760?
                  [t.dataset.phoneMp4,t.dataset.phoneWebm]:[t.dataset.mp4,t.dataset.webm])""")
                sources += page.locator('[data-player] source').evaluate_all('(s)=>s.filter(x=>!x.media || matchMedia(x.media).matches).map(x=>x.src)')
                video.scroll_into_view_if_needed()
                page.wait_for_timeout(700)
                for source in sources:
                    video.evaluate('(v,src)=>{v.src=src;v.load();v.play().catch(()=>{})}',source)
                    page.wait_for_function('()=>document.querySelector("[data-designer] video").currentTime>1.5',timeout=20000)
                    assert video.evaluate('(v)=>!v.error')
                    assert video.evaluate('(v)=>v.currentSrc') == urljoin(site+'/',source), source
                    results['videos'].append(dict(width=width,theme=theme,source=source))
                # Decoder fallback switches a selected WebM to the matching MP4 and plays it.
                video.evaluate('(v)=>{v.removeAttribute("src");v.load();v.dispatchEvent(new Event("error"))}')
                page.wait_for_function('()=>document.querySelector("[data-designer] video").src.endsWith(".mp4")')
                page.wait_for_function('()=>document.querySelector("[data-designer] video").currentTime>1.5')
                if args.media_only:
                    ctx.close()
                    print(f'PASS media {width} {theme}',flush=True)
                    continue
                # Observe a fresh hero run without a fake clock.
                page.reload(wait_until='networkidle')
                stage=page.locator('[data-hero]')
                stage.scroll_into_view_if_needed()
                page.wait_for_function('()=>document.querySelector("[data-hero]").dataset.phase==="speed"',timeout=20000)
                before=stage.evaluate('(s)=>({n:Number(s.dataset.read),t:performance.now()})')
                assert before['n'] >= 0, before
                page.wait_for_timeout(2200)
                after=stage.evaluate('(s)=>({n:Number(s.dataset.read),t:performance.now()})')
                rate=json.loads((ROOT/'website/speed.json').read_text())['published']
                expected=(after['t']-before['t'])/1000*rate/60
                assert abs((after['n']-before['n'])-expected)<6,(before,after,expected)
                page.wait_for_function('()=>document.querySelector("[data-hero]").dataset.phase==="done"',timeout=45000)
                elapsed=stage.evaluate('(s)=>(Number(s.dataset.speedFinished)-Number(s.dataset.speedStarted))/1000')
                assert abs(elapsed-5000*60/rate)<.35,elapsed
                expect(stage.locator('[data-count]')).to_have_text('5,000')
                assert stage.locator('[data-results] li').count() == 6
                ranks = stage.locator('.rank').all_text_contents()
                scores = stage.locator('.score').all_text_contents()
                assert ranks == ['1','1','3','3','3','6'], ranks
                assert scores == ['40/40','40/40','39/40','39/40','39/40','38/40'], scores
                assert stage.locator('.grade').all_text_contents() == ['A1']*6
                stage.screenshot(path=str(args.out/f'hero-complete-{width}-{theme}.png'))
                results['hero'].append(dict(width=width,theme=theme,sheets=5000,seconds=elapsed,expectedSeconds=5000*60/rate,ranks=ranks,scores=scores))
                workflow=page.locator('[data-player] video')
                workflow.scroll_into_view_if_needed()
                page.wait_for_function('()=>!document.querySelector("[data-player] video").paused')
                page.locator('h1').scroll_into_view_if_needed()
                page.wait_for_function('()=>document.querySelector("[data-player] video").paused')
                results['interactions'].append(dict(width=width,theme=theme,themePersistence=True,index=True,fields=True,hint=True,orbit=True,fallback=True,autoplayAndPause=True))
                ctx.close()
                print(f'PASS {width} {theme}: pages, videos, interactions, real-time hero',flush=True)
                (args.out/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
        # Delayed media must keep the poster visible in both motion modes and palettes.
        for width,height in [(1366,900),(390,844)]:
            for theme in ['dark','light']:
                for motion in ['no-preference','reduce']:
                    ctx = browser.new_context(viewport={'width':width,'height':height},reduced_motion=motion)
                    ctx.route('**/*',local_only)
                    ctx.route('**/assets/*',lambda route: route.abort() if urlsplit(route.request.url).path.endswith(('.mp4','.webm')) else local_only(route))
                    page = ctx.new_page()
                    page.add_init_script(f"localStorage.setItem('crator-site-theme','{theme}')")
                    page.goto(site+'/',wait_until='networkidle')
                    for selector in ['[data-designer]','[data-player]']:
                        root = page.locator(selector)
                        root.scroll_into_view_if_needed()
                        page.wait_for_timeout(750)
                        poster = root.locator('[data-clip-poster]')
                        expect(poster).to_be_visible()
                        assert poster.evaluate('(e)=>e.complete && e.naturalWidth>0')
                        assert root.locator('video').evaluate('(v)=>!!v.poster && !v.controls')
                        name = 'designer' if selector=='[data-designer]' else 'workflow'
                        root.screenshot(path=str(args.out/f'poster-{name}-{width}-{theme}-{motion}.png'))
                        results['posters'].append(dict(width=width,theme=theme,motion=motion,player=name,delayedMedia=True))
                    ctx.close()
        # Reduced motion keeps both videos stopped and their manual play/pause controls usable.
        ctx=browser.new_context(viewport={'width':390,'height':844},reduced_motion='reduce')
        ctx.route('**/*',local_only)
        page=ctx.new_page()
        page.goto(site+'/',wait_until='networkidle')
        page.locator('[data-player] video').scroll_into_view_if_needed()
        page.wait_for_timeout(600)
        assert page.locator('video').evaluate_all('(els)=>els.every(v=>v.paused && !v.controls && !!v.poster)')
        expect(page.locator('[data-player] [data-toggle]')).to_have_attribute('aria-label','Play the video')
        for selector in ['[data-designer]','[data-player]']:
            root = page.locator(selector)
            root.scroll_into_view_if_needed()
            expect(root.locator('[data-clip-poster]')).to_be_visible()
            root.locator('[data-toggle]').click()
            page.wait_for_function('(s)=>document.querySelector(s+" video").currentTime>1',arg=selector)
            expect(root.locator('[data-clip-poster]')).to_be_hidden()
            expect(root.locator('[data-toggle]')).to_have_attribute('aria-label','Pause the video')
            root.locator('[data-toggle]').click()
            assert root.locator('video').evaluate('(v)=>v.paused && !v.controls')
        page.locator('[data-open]').first.click()
        assert page.locator('dialog .segmented').evaluate('(e)=>getComputedStyle(e,"::before").animationName')=='none'
        results['reducedMotion']=True
        ctx.close()
        # Throwing storage methods must still give a dark first paint and a functioning toggle.
        ctx=browser.new_context()
        ctx.route('**/*',local_only)
        ctx.add_init_script("Storage.prototype.getItem=()=>{throw new Error('storage unavailable')};Storage.prototype.setItem=()=>{throw new Error('storage unavailable')}")
        page=ctx.new_page()
        page.on('pageerror',lambda error: results['errors'].append(str(error)))
        page.goto(site+'/',wait_until='networkidle')
        expect(page.locator('html')).to_have_attribute('data-theme','dark')
        page.locator('[data-theme-toggle]').click()
        expect(page.locator('html')).to_have_attribute('data-theme','light')
        results['storageUnavailable']=True
        assert not results['errors'],results['errors']
        ctx.close()
        browser.close()
    output_name = 'layout-results.json' if args.layout_only else 'media-results.json' if args.media_only else 'results.json'
    (args.out/output_name).write_text(json.dumps(results,indent=2),encoding='utf-8')
    print('PASS reduced motion, unavailable storage, no script errors',flush=True)

if __name__=='__main__': main()
