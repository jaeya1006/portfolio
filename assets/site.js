'use strict';
// Browsers usually open another local file in the PDF viewer.
if (window.location.protocol === 'file:') {
  const pdf = document.querySelector('.download');
  pdf.removeAttribute('download');
  pdf.textContent = 'PDF 열기';
}
const pointCases = {
  before: [3000, 0, '배정 전에는 고객에게 전액을 돌려줍니다. 30분 동안 배정되지 않아 자동 취소된 경우도 같습니다.'],
  after: [3000, 1000, '서버에 기록된 결제액 3,000P가 고객과 배송원에게 나뉘어 돌아갑니다.'],
  low: [800, 800, '배정 후 결제액이 1,000P보다 작으면 그 금액까지만 보상해 환불액이 음수가 되지 않게 합니다.']
};
const times = {"100": {"off": "197.09", "on": "5.31", "width": 2.69264}, "1000": {"off": "1,994.23", "on": "6.35", "width": 0.31827}};
const formats = new Intl.NumberFormat('ko-KR');
const put = (id, value) => { document.getElementById(id).textContent = value; };

function showSettlement(key) {
  const [total, courier, note] = pointCases[key];
  put('paid', formats.format(total)+'P');
  put('refund', formats.format(total-courier)+'P');
  put('reward', formats.format(courier)+'P');
  put('payout-desc', note);
  document.getElementById('refundbar').style.width = 100 * (total-courier) / total + '%';
}
function showMeasurement(size) {
  const row = times[size];
  put('volume', '분석 '+formats.format(size)+'건 · 문장 변경 '+formats.format(size * 1435)+'건');
  put('uncached', row.off+' ms');
  put('cached', row.on+' ms');
  document.getElementById('shortbar').style.width = row.width+'%';
}
document.querySelectorAll('[data-switch]').forEach(group => {
  const buttons = group.querySelectorAll('button');
  const update = group.dataset.switch === 'stats' ? showMeasurement : showSettlement;
  buttons.forEach(button => button.addEventListener('click', () => {
    buttons.forEach(option => option.setAttribute('aria-pressed', String(option === button)));
    update(button.dataset.choice);
  }));
  group.hidden = false;
});
const links = [...document.querySelectorAll('nav a')];
const sections = links.map(link => document.querySelector(link.hash));
function highlight() {
  const cutoff = document.querySelector('header').offsetHeight + 55;
  let position = sections.findLastIndex(section => section.getBoundingClientRect().top <= cutoff);
  if (window.scrollY + window.innerHeight >= document.documentElement.scrollHeight-3) position = sections.length-1;
  links.forEach((link,i) => {
    if (i === position) link.setAttribute('aria-current','location');
    else link.removeAttribute('aria-current');
  });
}
if (Array.prototype.findLastIndex) {
  highlight();
  window.addEventListener('scroll',highlight,{passive:true});
  window.addEventListener('resize',highlight);
}

// Keep the screenshot links usable without JavaScript and in browsers without dialog support.
const box = document.getElementById('lightbox');
if (box && typeof box.showModal === 'function') {
  const screen = document.getElementById('screen-full');
  const title = document.getElementById('screen-title');
  let opener;
  document.querySelectorAll('.capture').forEach(link => {
    link.setAttribute('aria-haspopup', 'dialog');
    link.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || event.button !== 0) return;
      event.preventDefault();
      opener = link;
      const name = link.dataset.caption;
      title.textContent = name;
      screen.alt = name + ' 화면. 팀 코드를 예시 데이터로 재현한 모습.';
      screen.src = link.href;
      document.getElementById('screen-original').href = link.href;
      box.dataset.screen = link.href.split('/').pop().split('.')[0];
      document.getElementById('screen-code').href = link.dataset.source;
      box.showModal();
      box.querySelector('.modal-image').scrollTop = 0;
    });
  });
  document.getElementById('close-dialog').addEventListener('click', () => box.close());
  box.addEventListener('click', event => {
    const r = box.getBoundingClientRect();
    if (event.target === box && (event.clientX < r.left || event.clientX > r.right ||
        event.clientY < r.top || event.clientY > r.bottom)) box.close();
  });
  box.addEventListener('close', () => { if (opener) opener.focus({preventScroll:true}); });
}
