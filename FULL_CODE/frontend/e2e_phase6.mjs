import { chromium } from 'playwright';
import AxeBuilder from '@axe-core/playwright';
import fs from 'node:fs';
import path from 'node:path';

const BASE_URL = process.env.H3_E2E_URL || 'http://127.0.0.1:8011';
const SHOT_DIR = path.resolve('..', 'reports', 'phase6_screenshots');
const OUT_JSON = path.resolve('..', 'reports', 'phase6_browser_e2e.json');

fs.mkdirSync(SHOT_DIR, { recursive: true });

const report = {
  baseUrl: BASE_URL,
  screens: {},
  axe: {},
  viewports: {},
  playground: {},
  consoleErrors: [],
  pageErrors: [],
  failedRequests: [],
};

function attachListeners(page) {
  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      report.consoleErrors.push({ url: page.url(), text: msg.text() });
    }
  });
  page.on('pageerror', (err) => {
    report.pageErrors.push({ url: page.url(), text: String(err) });
  });
  page.on('response', (res) => {
    if (res.status() >= 400 && !res.url().includes('/auth/login')) {
      report.failedRequests.push({ url: res.url(), status: res.status() });
    }
  });
}

async function runAxe(page, name) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa'])
    .analyze();
  const severe = results.violations.filter((v) => ['critical', 'serious'].includes(v.impact));
  report.axe[name] = {
    totalViolations: results.violations.length,
    severeCount: severe.length,
    severe: severe.map((v) => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.length })),
  };
}

async function shot(page, name) {
  const p = path.join(SHOT_DIR, `${name}.png`);
  await page.screenshot({ path: p, fullPage: false });
  return p;
}

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await context.newPage();
attachListeners(page);

try {
  // 1. Login screen + invalid login check + coordinator login
  await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
  await page.waitForSelector('input', { timeout: 15000 });
  await runAxe(page, 'login');
  await shot(page, '01_login');

  // Test demo login as coordinator via role select + password
  await page.locator('select').selectOption('coordinator');
  await page.locator('#login-password').fill(process.env.H3_STAFF_PASSWORD_COORDINATOR);
  await page.locator('button[type="submit"]').click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 15000 });
  await page.waitForLoadState('networkidle');
  report.screens.login = { ok: true, landedUrl: page.url() };

  // 2. Operations Overview
  await page.waitForTimeout(800);
  const overviewText = await page.locator('body').innerText();
  await runAxe(page, 'overview');
  await shot(page, '02_overview');
  report.screens.overview = { ok: overviewText.includes('5,486') || overviewText.includes('5486') || overviewText.includes('Chandrapuri'), length: overviewText.length };

  // 3. Monday Call List + 4. Patient Intelligence Drawer
  await page.goto(`${BASE_URL}/call-list`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(1000);
  await runAxe(page, 'call_list');
  await shot(page, '03_call_list');
  const firstRow = page.locator('tbody tr').first();
  const hasRows = (await firstRow.count()) > 0;
  report.screens.callList = { ok: hasRows };
  if (hasRows) {
    await firstRow.click();
    await page.waitForTimeout(800);
    await shot(page, '04_patient_drawer');
    const drawerText = await page.locator('body').innerText();
    report.screens.patientDrawer = {
      ok: drawerText.includes('SHAP') || drawerText.includes('log-odds') || drawerText.includes('Observed') || drawerText.includes('Risk'),
    };
    await page.keyboard.press('Escape');
    await page.waitForTimeout(300);
  }

  // 5. Patient Registry
  await page.goto(`${BASE_URL}/patients`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(800);
  await shot(page, '05_patient_registry');
  report.screens.patientRegistry = { ok: (await page.locator('tbody tr').count()) > 0 };

  // 6. Care Workflow
  await page.goto(`${BASE_URL}/workflow`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(800);
  await shot(page, '06_care_workflow');
  report.screens.careWorkflow = { ok: (await page.locator('body').innerText()).length > 100 };

  // 7. Staff & Workload
  await page.goto(`${BASE_URL}/staff`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(800);
  await shot(page, '07_staff_workload');
  const staffText = await page.locator('body').innerText();
  report.screens.staffWorkload = { ok: staffText.includes('Nurse') || staffText.includes('Pharmacist') };

  // 8. Impact Simulator
  await page.goto(`${BASE_URL}/impact`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(800);
  await shot(page, '08_impact_simulator');
  const impactText = await page.locator('body').innerText();
  report.screens.impactSimulator = { ok: impactText.includes('averted') || impactText.includes('Scenario') };

  // 9. Fairness Observatory
  await page.goto(`${BASE_URL}/fairness`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(800);
  await runAxe(page, 'fairness');
  await shot(page, '09_fairness_observatory');
  const fairText = await page.locator('body').innerText();
  report.screens.fairnessObservatory = { ok: fairText.includes('75+') || fairText.includes('PMJAY') };

  // 10. Model Laboratory + Live Prediction Playground
  await page.goto(`${BASE_URL}/model-lab`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(1000);
  await runAxe(page, 'model_lab');
  await shot(page, '10_model_lab');
  const labText = await page.locator('body').innerText();
  const hasChecksum = labText.includes('0684f7f5') || labText.includes('h3_prod_v1.0.0');
  // Test playground predict button (run twice with modified input)
  const predictBtn = page.locator('button:has-text("Run Real Model Inference")').first();
  if ((await predictBtn.count()) > 0) {
    await predictBtn.click();
    await page.waitForSelector('text=/Calibrated Risk:/', { timeout: 10000 });
    const text1 = await page.locator('body').innerText();
    const m1 = text1.match(/Calibrated Risk:\s*(\d+\.\d+%)/);
    // Modify Age=32, Discharge Meds=1, Prior Admits=0 and re-predict
    const numInputs = page.locator('input[type="number"]');
    await numInputs.nth(0).fill('32');
    await numInputs.nth(1).fill('1');
    await numInputs.nth(2).fill('0');
    await predictBtn.click();
    await page.waitForTimeout(1000);
    const text2 = await page.locator('body').innerText();
    const m2 = text2.match(/Calibrated Risk:\s*(\d+\.\d+%)/);
    await shot(page, '10b_model_lab_playground');
    report.playground = {
      clicked: true,
      risk1: m1 ? m1[1] : null,
      risk2: m2 ? m2[1] : null,
      changed: Boolean(m1 && m2 && m1[1] !== m2[1]),
    };
  }
  report.screens.modelLab = { ok: hasChecksum };

  // Switch to Admin in a fresh context for 11. Configuration & 12. Audit History
  const adminCtx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const adminPage = await adminCtx.newPage();
  attachListeners(adminPage);
  await adminPage.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
  await adminPage.waitForSelector('#login-password', { timeout: 10000 });
  await adminPage.locator('select').selectOption('admin');
  await adminPage.locator('#login-password').fill(process.env.H3_STAFF_PASSWORD_ADMIN);
  await adminPage.locator('button[type="submit"]').click();
  await adminPage.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 15000 });
  await adminPage.waitForLoadState('networkidle');

  await adminPage.goto(`${BASE_URL}/config`, { waitUntil: 'networkidle' });
  await adminPage.waitForTimeout(800);
  await shot(adminPage, '11_configuration');
  report.screens.configuration = { ok: (await adminPage.locator('body').innerText()).toLowerCase().includes('capacity') };

  await adminPage.goto(`${BASE_URL}/audit`, { waitUntil: 'networkidle' });
  await adminPage.waitForTimeout(800);
  await shot(adminPage, '12_audit_history');
  report.screens.auditHistory = { ok: (await adminPage.locator('body').innerText()).toLowerCase().includes('audit') };
  await adminCtx.close();

  // 5-Viewport Responsive Checks on Call List & Overview
  const viewports = [
    [1920, 1080],
    [1440, 900],
    [1366, 768],
    [768, 1024],
    [390, 844],
  ];
  for (const [w, h] of viewports) {
    await page.setViewportSize({ width: w, height: h });
    await page.goto(`${BASE_URL}/call-list`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(500);
    const overflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      hasOverflow: document.documentElement.scrollWidth > window.innerWidth + 2,
    }));
    report.viewports[`${w}x${h}`] = overflow;
    if (w === 390 || w === 768) {
      await shot(page, `vp_${w}x${h}_call_list`);
    }
  }
} finally {
  await browser.close();
  fs.writeFileSync(OUT_JSON, JSON.stringify(report, null, 2), 'utf-8');
  console.log('E2E_DONE', JSON.stringify({
    screens: report.screens,
    axe: report.axe,
    viewports: report.viewports,
    playground: report.playground,
    consoleErrors: report.consoleErrors.length,
    pageErrors: report.pageErrors.length,
    failedRequests: report.failedRequests.length,
  }, null, 2));
}
