import {test,expect} from '@playwright/test';
test('real API citizen journey, bilingual views and responsive preview',async({page})=>{
  const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto('/saved');await expect(page).toHaveURL(/login/);
  await page.getByRole('link',{name:'Create account',exact:true}).click();
  const email=`e2e-${Date.now()}@example.invalid`;
  await page.getByLabel('Full name',{exact:true}).fill('Demo Citizen');await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password',{exact:true}).fill('Aashraya-E2E-749!');await page.getByLabel('Confirm password').fill('Aashraya-E2E-749!');
  await page.getByRole('button',{name:'Create account',exact:true}).click();await expect(page).toHaveURL(/onboarding/);
  await page.getByLabel('Province',{exact:true}).selectOption({label:'Bagmati'});await page.getByLabel('District',{exact:true}).selectOption({label:'Kathmandu'});
  await page.getByRole('button',{name:'Save & explore'}).click();await expect(page).toHaveURL(/discover/);
  await expect(page.getByRole('heading',{name:'Recommended for you',exact:true})).toBeVisible();
  await expect(page.locator('.scheme-card').first()).toBeVisible();
  const card=page.locator('.scheme-card').first();const name=await card.locator('.card-title').innerText();
  await card.getByRole('button',{name:'Save scheme',exact:true}).click();await expect(card.getByRole('button',{name:'Remove from saved'})).toBeVisible();
  await expect(page.locator('.preview')).toHaveCount(0);
  await card.locator('.card-title').click();await expect(page.getByRole('heading',{name,exact:true})).toBeVisible();
  await expect(page.locator('.preview')).toContainText('Original source unavailable');
  await page.keyboard.press('Escape');await expect(page.locator('.preview')).toHaveCount(0);
  await card.locator('.card-title').click();await page.getByRole('link',{name:'Open details'}).click();await expect(page).toHaveURL(/schemes\//);
  await expect(page.getByRole('heading',{name:'Original sources',exact:true})).toBeVisible();
  const sourceEvidence=await page.locator('blockquote').first().innerText();
  await page.getByRole('button',{name:'नेपाली',exact:true}).click();await expect(page.locator('html')).toHaveAttribute('lang','ne');
  await expect(page.locator('blockquote').first()).toHaveText(sourceEvidence);
  await page.reload();await expect(page.locator('html')).toHaveAttribute('lang','ne');await page.getByRole('button',{name:'EN',exact:true}).click();await expect(page.locator('html')).toHaveAttribute('lang','en');
  await page.getByRole('link',{name:/Saved schemes/}).click();await expect(page.locator('.scheme-card')).toHaveCount(1);await expect(page.locator('.card-title')).toHaveText(name);
  await page.reload();await expect(page.locator('.scheme-card')).toHaveCount(1);
  await page.getByRole('link',{name:'Discover & explore',exact:true}).click();
  await page.getByRole('searchbox',{name:'Search schemes',exact:true}).fill('शैक्षिक');await expect(page).toHaveURL(/q=/);await expect(page.locator('.scheme-card').first()).toBeVisible();
  await expect(page.getByRole('heading',{name:'Recommended for you',exact:true})).toHaveCount(0);
  await page.locator('.scheme-card .card-title').first().click();await page.getByRole('link',{name:'Open details'}).click();await page.getByRole('link',{name:'Back to schemes'}).click();await expect(page).toHaveURL(/q=/);
  await page.getByRole('button',{name:'Clear filters',exact:true}).click();
  for(const width of [360,390,768,1024,1440]){
    await page.setViewportSize({width,height:900});
    await expect(page.locator('.card-title').first()).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
    await page.locator('.card-title').first().click();await expect(page.locator('.preview')).toBeVisible();
    if(width<761){await expect(page.getByRole('dialog',{name:'Quick preview'})).toBeVisible();await expect(page.getByRole('link',{name:'Open details'})).toBeVisible();await expect(page.getByRole('button',{name:'Close preview'})).toBeFocused();await page.keyboard.press('Shift+Tab');await expect(page.getByRole('link',{name:'Open details'})).toBeFocused();}
    await page.keyboard.press('Escape');await expect(page.locator('.preview')).toHaveCount(0);
  }
  await page.screenshot({path:'../docs/discover-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'नेपाली',exact:true}).click();await expect(page.locator('html')).toHaveAttribute('lang','ne');await expect(page.locator('.card-title').first()).toContainText('नमुना');await expect(page.locator('.skeleton')).toHaveCount(0);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:'../docs/discover-mobile-nepali.png'});await page.getByRole('button',{name:'EN',exact:true}).click();await expect(page.locator('html')).toHaveAttribute('lang','en');
  await page.getByRole('link',{name:'My profile',exact:true}).click();await page.getByLabel('Full name',{exact:true}).fill('Updated Citizen');await page.getByRole('button',{name:'Save changes',exact:true}).click();await expect(page.getByRole('status')).toContainText('Profile updated');await page.reload();await expect(page.getByLabel('Full name',{exact:true})).toHaveValue('Updated Citizen');
  await page.getByRole('button',{name:'Sign out',exact:true}).click();await expect(page).toHaveURL(/login/);
  await page.getByLabel('Email address').fill(email);await page.getByLabel('Password',{exact:true}).fill('Aashraya-E2E-749!');await page.getByRole('button',{name:'Sign in',exact:true}).click();await expect(page).toHaveURL(/discover/);
  await page.getByRole('link',{name:/Saved schemes/}).click();await expect(page.locator('.scheme-card')).toHaveCount(1);await page.getByRole('button',{name:'Remove from saved'}).click();await expect(page.getByRole('heading',{name:'No saved schemes yet'})).toBeVisible();
  await page.getByRole('link',{name:'My profile',exact:true}).click();await page.getByRole('button',{name:'Delete account',exact:true}).click();const modal=page.getByRole('dialog');await modal.getByLabel('Password',{exact:true}).fill('Aashraya-E2E-749!');await modal.getByLabel('Confirmation',{exact:true}).fill('DELETE');await modal.getByRole('button',{name:'Delete account',exact:true}).click();await expect(page).toHaveURL(/signup/);
  expect(errors).toEqual([]);
});
