import { test, expect, type Page } from '@playwright/test';

const sales = '1'.repeat(32);
const other = '2'.repeat(32);
async function setup(page: Page, fail = () => false) {
  const requests: { id: string; table?: string; prompt: string }[] = [];
  const team = '3'.repeat(32);
  await page.addInitScript(() => {
    localStorage.setItem('qurate_auth_generation', '2026-12-02-full-reset');
    localStorage.setItem('accessToken', 'test');
    localStorage.setItem('refreshToken', 'test');
    localStorage.setItem('qurate_user', JSON.stringify({name:'Sam',user_id:'id',email:'demo@example.org'}));
  });
  await page.route('http://127.0.0.1:1008/**', async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const id = req.headers()['x-chat-id'];
    const respond = (data: unknown) => route.fulfill({ json: { status: 200, data } });
    if (path === '/workspaces') return respond([{ workspace_id: team, name: 'Research', members: [] }]);
    if (path === '/chats') return respond(req.headers()['x-workspace-id'] ? [] :
      [{id:sales,title:'Sales report'}, {id:other,title:'Other chat'}]);
    if (path === '/chat-history') {
      if (req.method() !== 'GET') {
        expect(id).toBe(other);
        return respond({});
      }
      const content = id === sales ? 'Orders by region' : 'Second message';
      return route.fulfill({json:{status:200,anotherValid:[{role:'user', content, response:{type:'text', response:content}}]}});
    }
    if (path === '/tables') {
      if (fail()) return route.fulfill({status:503,json:{}});
      return respond([{name:'orders',kind:'table',columns:[{ name:'total',type:'numeric',primary:false }],links:[]}]);
    }
    if (path === '/tables/preview') {
      const query = req.postDataJSON();
      const rows = query.search ? [] : [[query.offset ? '77' : query.sort ? '40' : '90']];
      return respond({ columns:['total'],rows,limit:1,more:!query.offset && !!rows.length });
    }
    if (path === '/prompt2query/stream') {
      requests.push({id,...req.postDataJSON()});
      const data = {status:200,data:{type:'text',response:'Your result'}};
      return route.fulfill({contentType:'text/event-stream',body:'event: result\ndata: ' + JSON.stringify(data) + '\n\n'});
    }
    return respond({});
  });
  await page.goto('/dashboard');
  await expect(page.getByText('Orders by region')).toBeVisible();
  return requests;
}
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
test('New Chat creates a distinct thread and old messages stay separate', async ({page}) => {
  const calls = await setup(page);
  await button(page,'New Chat').click();
  await expect(page.getByText('Orders by region')).toHaveCount(0);
  await page.getByRole('textbox',{name:'Ask Qurate about your data'}).fill('First request');
  await button(page,'Send prompt').click();
  await expect(button(page,'First request')).toBeVisible();
  expect(calls[0].id).toMatch(/^[a-f0-9]{32}$/);
  expect(calls[0].id).not.toBe(sales);
  await button(page,'Other chat').click();
  await expect(page.getByText('Second message')).toBeVisible();
  await expect(page.getByText('Your result')).toHaveCount(0);
  await button(page,'Sales report').click();
  await expect(page.getByText('Orders by region')).toBeVisible();
});
test('rename, search and remove one conversation', async ({page}) => {
  await setup(page);
  await button(page,'Rename or delete Other chat').click();
  await page.getByLabel('Chat name', {exact:true}).fill('Quarterly report');
  await button(page,'Save chat name').click();
  await expect(button(page,'Quarterly report')).toBeVisible();
  await page.getByLabel('Search chats').fill('quarter');
  await expect(button(page,'Sales report')).toHaveCount(0);
  await button(page,'Rename or delete Quarterly report').click();
  page.once('dialog', d => d.accept());
  await button(page,'Delete chat').click();
  await expect(button(page,'Sales report')).toBeVisible();
  await expect(button(page,'Quarterly report')).toHaveCount(0);
});
test('table explorer passes only the selection and retains the same thread', async ({page}) => {
  const calls = await setup(page);
  await button(page,'Tables').click();
  await button(page,'Open orders').click();
  await expect(page.getByRole('cell',{name:'90'})).toBeVisible();
  await page.getByLabel('Ask Qurate about your data').fill('How many rows?');
  await button(page,'Send prompt').click();
  await expect(page.getByText('Your result')).toBeVisible();
  expect(calls).toEqual([{id:sales,table:'orders',prompt:'How many rows?'}]);
  await button(page,'Full chat').click();
  await expect(page.getByText('Your result')).toBeVisible();
  await page.getByLabel('Ask Qurate about your data').fill('List tables');
  await button(page,'Send prompt').click();
  await expect(page.getByText('Your result')).toHaveCount(2);
  expect(calls[1]).toEqual({id:sales,prompt:'List tables'});
});
test('recover, search map fields, page, sort, export and filter rows', async ({page}) => {
  let offline = true;
  await setup(page, () => offline);
  await button(page,'Tables').click();
  await expect(button(page,'Try again')).toBeVisible();
  offline = false;
  await button(page,'Try again').click();
  await button(page,'Zoom out').click();
  await expect(button(page,'90%')).toBeVisible();
  await page.getByLabel('Find tables or columns').fill('missing');
  await expect(page.getByText('No matching tables or columns.')).toBeVisible();
  await page.getByLabel('Find tables or columns').fill('total');
  await button(page,'Open orders').click();
  await button(page,'Next').click();
  await expect(page.getByRole('cell',{name:'77'})).toBeVisible();
  await button(page,'Previous').click();
  await page.getByRole('columnheader').getByRole('button').click();
  await expect(page.getByRole('cell',{name:'40'})).toBeVisible();
  const download = page.waitForEvent('download');
  await button(page,'Page CSV').click();
  expect((await download).suggestedFilename()).toBe('orders-preview.csv');
  await page.getByLabel('Search rows').fill('nonexistent');
  await button(page,'Run search').click();
  await expect(page.getByText('No matching rows.')).toBeVisible();
});
test('workspace switch clears old conversation, results and table selection', async ({page}) => {
  await setup(page);
  await button(page,'Tables').click();
  await button(page,'Open orders').click();
  await page.getByLabel('Workspace',{exact:true}).selectOption({label:'Research'});
  await expect(page.getByText('Your first question starts a saved chat.')).toBeVisible();
  await expect(page.getByText('Orders by region')).toHaveCount(0);
  await expect(page.getByLabel('Clear table context')).toHaveCount(0);
});
test('phone uses full width for tables and switches to the same chat', async ({page}) => {
  await page.setViewportSize({width:390,height:820});
  await setup(page);
  await button(page,'Explore tables').click();
  await button(page,'Open orders').click();
  await button(page,'Show chat').click();
  await expect(page.getByText('Orders by region')).toBeVisible();
  await expect(page.getByLabel('Clear table context')).toBeVisible();
  await button(page,'Hide chat').click();
  await expect(page.getByRole('cell',{name:'90'})).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('bulk approvals show all rows and stay pending until explicitly confirmed', async ({page}) => {
  await setup(page);
  let commits = 0;
  const data = {status:200, data:{type:'confirmation', response:{
    action:'insert_rows', table:'students_marks', message:'Add 50 rows to table students_marks?',
    details:'INSERT INTO students_marks ...', token:'demo',
    preview:{columns:['student_id','student_name','subject','marks','marked_at'],
      rows:Array.from({length:50}, (_,i)=>[String(i+1),"'Demo " + (i+1) + "'","'Computer Science'",'87',"'2026-11-13 12:30:00'"])},
  }}};
  await page.route('**/prompt2query/stream', route => route.fulfill({
    contentType:'text/event-stream',body:': keep-alive\r\n\r\nevent: result\r\ndata: ' + JSON.stringify(data) + '\r\n\r\n',
  }));
  await page.route('**/confirm-operation', route => {
    commits += 1;
    expect(route.request().headers()['x-chat-id']).toBe(sales);
    return route.fulfill({json:{status:200,data:{response:'Added 50 rows.'}}});
  });
  await page.getByLabel('Ask Qurate about your data').fill('Insert 50 fictional students');
  await button(page,'Send prompt').click();
  const preview = page.getByRole('region', {name:'Rows to insert'});
  await expect(preview.locator('tbody tr')).toHaveCount(50);
  await expect(preview.getByText('Demo 50')).toBeAttached();
  expect(commits).toBe(0);
  await button(page,'Confirm change').click();
  await expect(page.getByText('Added 50 rows.')).toBeVisible();
  await expect(button(page,'Confirm change')).toHaveCount(0);
  expect(commits).toBe(1);
});
test('interrupted stream shows recovery and never automatically resubmits', async ({page}) => {
  const calls = await setup(page);
  await page.route('**/prompt2query/stream', route => route.abort('failed'), {times:1});
  await page.getByLabel('Ask Qurate about your data').fill('Insert 50 students');
  await button(page,'Send prompt').click();
  await expect(page.getByRole('alert')).toContainText('connection was interrupted');
  expect(calls).toHaveLength(0);
  await button(page,'Try again').click();
  await expect(page.getByText('Your result')).toBeVisible();
  expect(calls).toEqual([{id:sales,prompt:'Insert 50 students'}]);
});
