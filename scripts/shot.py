import asyncio, sys
from playwright.async_api import async_playwright

THREE = '/home/claude/vendor/package/build/three.min.js'
OUT = '/home/claude/shots/'

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        w, h = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (1280, 760)
        pg = await b.new_page(viewport={'width': w, 'height': h}, has_touch=w < 600, is_mobile=w < 600)
        logs = []
        pg.on('console', lambda m: logs.append(f'{m.type}: {m.text}'))
        pg.on('pageerror', lambda e: logs.append(f'PAGEERROR: {e}'))
        async def route(r):
            u = r.request.url
            if 'cdnjs' in u:
                await r.fulfill(path=THREE, content_type='application/javascript')
            elif 'fonts.g' in u:
                await r.abort()
            else:
                await r.continue_()
        await pg.route('**/*', route)
        import os
        if os.environ.get('HOUR'):
            await pg.add_init_script("localStorage.setItem('utk-settings',JSON.stringify({live:false,hour:%s,gameday:%s,life:true,sound:false,view:'third',quality:'high'}));localStorage.setItem('utk-seenHelp2','true')"%(os.environ['HOUR'],os.environ.get('GD','false')))
        await pg.goto('http://localhost:8765/index.html')
        await pg.wait_for_function("!document.getElementById('play').disabled", timeout=60000)
        await pg.wait_for_timeout(2500)
        await pg.screenshot(path=OUT + 'title.png')
        await pg.click('#play')
        await pg.wait_for_timeout(300)
        if await pg.is_visible('#helpx'): await pg.click('#helpx')
        await pg.wait_for_timeout(1500)
        await pg.screenshot(path=OUT + 'play.png')
        if w >= 600:
            await pg.keyboard.down('KeyW'); await pg.keyboard.down('ShiftLeft')
            await pg.wait_for_timeout(3000)
            await pg.keyboard.up('KeyW'); await pg.keyboard.up('ShiftLeft')
            await pg.screenshot(path=OUT + 'walk.png')
            await pg.click('#tourb'); await pg.wait_for_timeout(300)
            await pg.screenshot(path=OUT + 'tour.png')
            # go to Neyland
            await pg.click('#tour button[data-t="1"]'); await pg.wait_for_timeout(1500)
            await pg.click('#tourb')
            await pg.mouse.wheel(0, 800); await pg.wait_for_timeout(800)
            await pg.screenshot(path=OUT + 'neyland.png')
            await pg.click("#tourb"); await pg.click("#tour button[data-t=\"16\"]"); await pg.click("#tourb"); await pg.wait_for_timeout(1500)
            await pg.screenshot(path=OUT + 'sun.png')
            await pg.keyboard.press('KeyM'); await pg.wait_for_timeout(800)
            await pg.screenshot(path=OUT + 'map.png')
            await pg.click('#mapx')
            await pg.click('#custb'); await pg.wait_for_timeout(1200)
            sfx=os.environ.get('SFX','')
            import shutil
            for n in ['title','play','walk','tour','neyland','sun','map']:
                shutil.copy(OUT+n+'.png',OUT+n+sfx+'.png')
            await pg.screenshot(path=OUT + 'custom.png')
        print('\n'.join(logs[:30]))
        await b.close()

asyncio.run(main())
