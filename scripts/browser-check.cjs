const assert = require('node:assert/strict')
const { mkdir } = require('node:fs/promises')
const path = require('node:path')
const { chromium } = require(process.env.TRUTHLENS_PLAYWRIGHT)
const origin = process.env.TRUTHLENS_BROWSER_ORIGIN ?? 'http://127.0.0.1:8000'
const screenshotDirectory = process.env.TRUTHLENS_SCREENSHOT_DIR
const screenshotFixture = path.resolve(__dirname, '../frontend/public/demo-assets/qr.png')
;(async () => {
  if (screenshotDirectory) await mkdir(screenshotDirectory, {recursive:true})
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  try {
    for (const viewport of [{width: 1440,height: 900}, {width: 390,height: 844}]) {
      const context = await browser.newContext({viewport, isMobile: viewport.width < 500, hasTouch: viewport.width < 500})
      const page = await context.newPage()
      const errors = []
      page.on('pageerror', error => errors.push(error.message))
      const probe = await page.request.get(origin + '/ready')
      assert.equal(probe.status(), 200)
      const readiness = await probe.json()
      assert.equal(readiness.status, 'ready')
      assert.equal(readiness.ocr_status, 'ready')
      assert.equal(readiness.email_mode, 'email')
      assert.equal(Object.values(readiness.missing_models).flat().length, 0)
      for (const kind of ['text', 'email', 'url', 'screenshot', 'claim']) {
        await page.goto(origin + '/analyze/' + kind)
        if (kind === 'screenshot') {
          await page.getByLabel('Screenshot', { exact: true }).setInputFiles(screenshotFixture)
        } else if (kind === 'url') {
          await page.getByRole('textbox', { name: 'URL to scan' }).fill('example.com')
        } else {
          await page.getByRole('button', {name:'Use example'}).click()
        }
        const pending = page.waitForResponse(response => response.url().endsWith('/api/v1/analyze/' + kind))
        await page.getByRole('button', {name:'Run analysis'}).click()
        const response = await pending
        assert.equal(response.status(), 200)
        const data = await response.json()
        await page.waitForURL('**/results/*')
        if (kind === 'claim') {
          assert.equal(data.fact.state, 'supported')
          await page.getByRole('heading', {name:'Supporting evidence'}).waitFor()
        } else {
          assert.ok(data.risk.score !== null)
          assert.deepEqual(data.notices, [])
          if (kind === 'email') assert.equal(data.text_model_dataset, 'email')
          await page.getByText('Held-out calibration', { exact: true }).first().waitFor()
          if (kind === 'screenshot') {
            assert.equal(data.ocr.qr_count, 1)
            assert.ok(data.ocr.text.toLowerCase().includes('pay upfront'))
            await page.getByRole('heading', {name:'Screenshot inspection'}).waitFor()
          }
        }
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
      }
      await page.goto(origin + '/models')
      await page.getByRole('columnheader', {name:'DistilBERT'}).waitFor()
      const threshold = page.getByLabel('Benchmark classification threshold')
      await threshold.selectOption('5')
      assert.equal(await threshold.locator('option:checked').textContent(), '0.75')
      if (screenshotDirectory && viewport.width > 500) {
        await page.screenshot({path:path.join(screenshotDirectory, 'model-performance.jpg'), type:'jpeg', quality:88})
      }
      await page.getByRole('button', {name:'Email spam benchmark'}).click()
      await page.getByRole('columnheader', {name:'Random Forest'}).waitFor()
      await page.getByRole('button', {name:'URL reputation benchmark'}).click()
      await page.getByRole('columnheader', {name:'XGBoost'}).waitFor()
      await page.getByText('Logistic', {exact:true}).waitFor()
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
      await page.goto(origin + '/demo')
      await page.getByRole('heading', {name:'Demo lab'}).waitFor()
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), '/demo')
      if (screenshotDirectory) {
        await page.screenshot({path:path.join(screenshotDirectory, 'demo-' + viewport.width + '.jpg'), type:'jpeg', quality:88})
      }
      const screenshot = page.getByRole('heading', {name:'A QR payment request'}).locator('..')
      const demoResponse = page.waitForResponse(response => response.url().endsWith('/api/v1/analyze/screenshot'))
      await screenshot.getByRole('button', {name:'Analyze sample'}).click()
      assert.equal((await demoResponse).status(), 200)
      await page.getByRole('heading', {name:'Screenshot inspection'}).waitFor()
      await page.getByRole('meter', {name:'OCR engine confidence'}).waitFor()
      if (screenshotDirectory && viewport.width > 500) {
        await page.screenshot({path:path.join(screenshotDirectory, 'screenshot-analysis.jpg'), type:'jpeg', quality:88})
      }
      await page.getByRole('link', {name:'Back to demo lab'}).click()
      await page.getByRole('heading', {name:'Demo lab'}).waitFor()
      for (const route of ['/', '/welcome', '/results', '/history', '/explainability', '/datasets', '/settings', '/about']) {
        await page.goto(origin + route)
        await page.getByRole('heading', {level:1}).first().waitFor()
        if (route === '/datasets') {
          await page.getByRole('heading', {name:'SpamAssassin Public Corpus'}).waitFor()
        }
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), route)
      }
      assert.deepEqual(errors, [])
      await context.close()
      console.log(viewport.width + 'px: 5 analysis workflows, 3 benchmarks, demo replay and 8 additional routes')
    }
  } finally {
    await browser.close()
  }
})().catch(error => { console.error(error); process.exitCode = 1 })
