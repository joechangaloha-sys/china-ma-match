const isChinese = Boolean(document.documentElement?.lang?.startsWith('zh'));
const tr = (en, zh) => isChinese ? zh : en;

const content = document.querySelector('#teaser-content');
const feedback = document.querySelector('#feedback-line');

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function formatDate(value) {
  return new Intl.DateTimeFormat(isChinese ? 'zh-CN' : 'en-GB', {
    day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Asia/Shanghai'
  }).format(new Date(`${value}T00:00:00+08:00`));
}

const millions = value => { const m = value / 1000000; return Number.isInteger(m) ? m : m.toFixed(1); };

// 人民币2,500万元至4,000万元 / RMB 25–40 million
function range(min, max) {
  const wan = value => `${(value / 10000).toLocaleString('zh-CN')}万元`;
  return isChinese ? `人民币${wan(min)}至${wan(max)}` : `RMB ${millions(min)}–${millions(max)} million`;
}

// "strategic buyers, consolidators and owner-operators" / "产业投资者、整合方及收购方"
function buyerList(items) {
  if (isChinese) return items.length > 1 ? `${items.slice(0, -1).join('、')}及${items.at(-1)}` : items.join('');
  const plural = items.map(item => `${item.charAt(0).toLowerCase()}${item.slice(1)}s`);
  return plural.length > 1 ? `${plural.slice(0, -1).join(', ')} and ${plural.at(-1)}` : plural.join('');
}

function renderTeaser(data) {
  const e = escapeHtml;
  const list = items => items.map(item => `<li>${e(item)}</li>`).join('');
  const rows = [
    [tr('Sector', '所属行业'), data.industry_l2],
    [tr('Location', '所在地区'), data.region_public],
    [tr('In business', '经营年限'), data.operating_history_public],
    [tr(`Revenue (${data.financial_period_public})`, `营业收入（${data.financial_period_public}）`), range(data.revenue_min, data.revenue_max)],
    [tr(`${data.profit_metric_type} (${data.financial_period_public})`, `${data.profit_metric_type}（${data.financial_period_public}）`), range(data.profit_min, data.profit_max)],
    [tr('Employees', '员工人数'), tr(`${data.employee_count_min}–${data.employee_count_max}`, `${data.employee_count_min}至${data.employee_count_max}人`)],
    [tr('Locations', '经营网点'), tr(`${data.site_count_min}–${data.site_count_max}`, `${data.site_count_min}至${data.site_count_max}处`)],
    [tr('For sale', '拟出售'), data.transaction_type_public],
  ].map(([label, value]) => `<tr><th scope="row">${e(label)}</th><td>${e(value)}</td></tr>`).join('');

  content.innerHTML = `
    <p class="tags"><span>${e(data.industry_l1)}</span><span>${e(data.region_public)}</span><span>${e(data.transaction_type_public)}</span></p>
    <h2 class="teaser-title">${e(data.public_headline)}</h2>
    <p class="as-of">${e(tr(`${data.project_code} · information as of ${formatDate(data.information_as_of)}`, `${data.project_code} · 资料基准日：${formatDate(data.information_as_of)}`))}</p>

    <section>
      <h3>${tr('At a glance', '概况')}</h3>
      <table class="facts"><tbody>${rows}</tbody></table>
      <p class="small">${e(tr(`Figures are based on ${data.financial_basis_public.toLowerCase()} and have not been audited.`, `财务数据来自${data.financial_basis_public}，未经审计。`))}</p>
    </section>

    <section>
      <h3>${tr('The business', '业务介绍')}</h3>
      <p>${e(data.business_summary_public)}</p>
      <p>${e(tr(`Customers: ${data.customer_mix_public.charAt(0).toLowerCase()}${data.customer_mix_public.slice(1)}. ${data.revenue_quality_public}`, `客户为${data.customer_mix_public}。${data.revenue_quality_public}`))}</p>
    </section>

    <section>
      <h3>${tr('Key highlights', '项目要点')}</h3>
      <ul class="ticks">${list(data.highlights.map(item => item.text))}</ul>
    </section>

    <section>
      <h3>${tr('About the sale', '交易安排')}</h3>
      <p>${e(tr(`${data.stake_description_public}. ${data.reason_for_sale_public}`, `${data.stake_description_public}。${data.reason_for_sale_public}`))}</p>
      <p>${e(tr(`Suitable for ${buyerList(data.target_buyer_types)}.`, `适合${buyerList(data.target_buyer_types)}。`))}</p>
    </section>

    <section>
      <h3>${tr('What has been checked', '已核对的资料')}</h3>
      <ul class="ticks">${list(data.checks_completed_public)}</ul>
      <p class="small">${tr('Only the items above were checked. This is not a guarantee of the business or its results.', '仅核对上述事项，不构成对企业经营或业绩的保证。')}</p>
    </section>

    <section>
      <h3>${tr('Next step', '后续流程')}</h3>
      <p>${e(data.next_step_text)}${tr(' ', '')}${e(data.process_timeline_public)}</p>
    </section>

    <section class="notice">
      <h3>${tr('Important notice', '重要提示')}</h3>
      <p>${tr('This teaser is for preliminary discussion only. It is not an offer, recommendation, valuation or guarantee. Information comes from the seller and may change. Buyers must do their own due diligence. Please do not forward this teaser.', '本项目简介仅供初步讨论，不构成要约、投资建议、估值意见或任何保证。资料由卖方提供，可能发生变更。买方应自行开展尽职调查。请勿转发本项目简介。')}</p>
    </section>
  `;
}

function setFeedback(message) {
  feedback.textContent = message;
}

async function copyTeaser() {
  const text = content.innerText;
  try {
    await navigator.clipboard.writeText(text);
  } catch (error) {
    const helper = document.createElement('textarea');
    helper.value = text;
    document.body.append(helper);
    helper.select();
    document.execCommand('copy');
    helper.remove();
  }
  setFeedback(tr('Copied.', '已复制。'));
}

async function initialise() {
  document.querySelector('#copy-button').addEventListener('click', copyTeaser);
  document.querySelector('#print-button').addEventListener('click', () => window.print());
  try {
    const response = await fetch('data/teaser.json', { cache: 'no-store' });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    renderTeaser(await response.json());
  } catch (error) {
    content.innerHTML = `<p class="loading">${tr('The teaser could not be loaded. Please reload the page.', '项目简介加载失败，请刷新页面。')}</p>`;
  }
}

initialise();
