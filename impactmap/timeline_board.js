// Draws the timeline markup from Python, scrolls it sideways and reports a clicked card.
// A double-click also fires two clicks, so a click waits CLICK_DELAY ms; a double-click in that
// time cancels it and opens the card's GitHub page instead.
// The chart is wider than the page when it holds finished work: about VISIBLE_DAYS days fit, it
// opens at today, and it is moved by dragging, by scrolling sideways or with the buttons next to
// Add Task (timeline.NAV: plain HTML outside this component, found by their data-imt-go).
// A card of work in flight (data-row) can be dragged up or down to another place in the list: the
// cards in between make room while it moves, and on drop `moved` ({id, index}) tells Python, which
// keeps that order for this session.
// My own task (data-from, data-to) has a handle on each end: dragging one moves that end by whole
// days, never before today nor past the other end, and on drop `resized` ({from, to}, YYYY-MM-DD)
// tells Python, which keeps those days for this session.
const CLICK_DELAY = 250;
const VISIBLE_DAYS = 12;          // timeline.DAYS_BEFORE + DAYS_AFTER + 1
const DRAG_START = 5;             // px the pointer moves before a press becomes a drag
const HOVER_DELAY = 350;          // ms the pointer rests on a card before its hover card shows

// Where the user left the chart, so a rerun (a card click, Add Task) does not jump back to today.
let lastScroll = null;
// What the buttons next to Add Task do to the chart drawn last; one listener for the whole page.
if (!window.__imtNav) {
  window.__imtNav = { go: null };
  document.addEventListener('click', (e) => {
    const button = e.target.closest && e.target.closest('[data-imt-go]');
    if (button && window.__imtNav.go) window.__imtNav.go(button.dataset.imtGo);
  });
}

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const root = parentElement.querySelector('.imt-root');
  if (!root || !data) return;
  if (root.dataset.drawn !== data.html) {
    root.innerHTML = data.html;      // built and escaped by timeline.html()
    root.dataset.drawn = data.html;
    setUp(root, setTriggerValue);
  }
}

function setUp(root, setTriggerValue) {
  const scroller = root.querySelector('.imt-scroll');
  const chart = scroller && scroller.querySelector('.imt');
  const clip = root.querySelector('.imt-days-clip');
  const days = root.querySelector('.imt-days');
  if (!scroller || !chart) return;
  const col = () => scroller.clientWidth / VISIBLE_DAYS;
  // The days sit in a sticky header outside the scrolling box (timeline.html): moved along with it.
  // A bar that starts left of the view keeps its avatar and title in view: its padding grows by the
  // part that is scrolled out, up to the point where the text would leave the bar.
  const bars = [...scroller.querySelectorAll('.imt-bar')];
  const follow = () => {
    const left = scroller.scrollLeft;
    if (days) days.style.transform = `translateX(${-left}px)`;
    bars.forEach((bar) => {
      const hidden = left - bar.offsetLeft;
      const room = bar.offsetWidth - 160;
      bar.style.paddingLeft = hidden > 0 && room > 0 ? `${14 + Math.min(hidden, room)}px` : '';
    });
  };
  const toToday = () => {
    // Today in the same place as before scrolling existed: DAYS_BEFORE columns from the left edge.
    const today = Number(chart.dataset.today) || 0;
    return Math.max(0, (today - (VISIBLE_DAYS - 5)) * col());
  };
  const resize = () => { root.style.setProperty('--col', `${col()}px`); follow(); };
  resize();
  scroller.scrollLeft = lastScroll ?? toToday();
  follow();
  new ResizeObserver(resize).observe(scroller);
  scroller.addEventListener('scroll', () => { lastScroll = scroller.scrollLeft; follow(); });

  window.__imtNav.go = (go) => {
    if (!scroller.isConnected) return;
    const left = go === 'today' ? toToday() : scroller.scrollLeft + Number(go) * col();
    scroller.scrollTo({ left, behavior: 'smooth' });
  };

  // Drag sideways to scroll; drag a card up or down to move it to another row. Which one is decided
  // by the pointer's first DRAG_START px. The pointer is captured only once it has moved, so a plain
  // click still reaches the card under it; the click that ends a drag is swallowed.
  // The dates header can be dragged too, and a sideways wheel over it scrolls the chart.
  const rowH = Number(chart.dataset.rowH) || 78;
  const topOf = (row) => `${row * rowH + 16}px`;           // as timeline.html places a bar
  const rowCards = [...chart.querySelectorAll('.imt-bar[data-row]')]
    .sort((a, b) => Number(a.dataset.row) - Number(b.dataset.row));
  // The list with `card` taken out and put back at `index`.
  const reordered = (card, index) => {
    const rest = rowCards.filter((c) => c !== card);
    rest.splice(index, 0, card);
    return rest;
  };
  // Days as column numbers on this chart: column 0 is data-first-day.
  const DAY = 86400000;
  const firstDay = Date.parse(`${chart.dataset.firstDay}T00:00:00Z`);
  const columnOf = (iso) => Math.round((Date.parse(`${iso}T00:00:00Z`) - firstDay) / DAY);
  const dayOf = (column) => new Date(firstDay + column * DAY).toISOString().slice(0, 10);
  const columnCount = Number(getComputedStyle(chart).getPropertyValue('--n')) || 1;
  const todayColumn = Number(chart.dataset.today) || 0;
  const MIN_COLUMNS = 2;                                    // timeline.MIN_COLUMNS
  // Where my task is drawn while an end is dragged, and the days shown in its subtitle.
  const placeResized = (card, from, to) => {
    const last = Math.max(to, from + MIN_COLUMNS - 1);
    card.style.left = `${(100 * from) / columnCount}%`;
    card.style.width = `${(100 * (last - from + 1)) / columnCount}%`;
    const sub = card.querySelector('.imt-sub');
    if (sub) sub.textContent = `${dayOf(from).slice(5).replace('-', '/')} → ${dayOf(to).slice(5).replace('-', '/')}`;
  };
  let press = null;
  let dragged = false;
  let index = null;
  [scroller, clip].filter(Boolean).forEach((area) => {
    area.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      const card = area === scroller && e.target.closest ? e.target.closest('.imt-bar[data-row]') : null;
      const handle = card && card.dataset.from && e.target.closest('.imt-handle');
      press = { x: e.clientX, y: e.clientY, left: scroller.scrollLeft, id: e.pointerId, area, card, mode: null };
      if (handle) {
        press.edge = handle.dataset.edge;
        press.from = columnOf(card.dataset.from);
        press.to = columnOf(card.dataset.to);
        press.days = [press.from, press.to];
      }
      dragged = false;
    });
    area.addEventListener('pointermove', (e) => {
      if (!press || press.area !== area || e.pointerId !== press.id) return;
      const dx = e.clientX - press.x;
      const dy = e.clientY - press.y;
      if (!press.mode) {
        if (Math.max(Math.abs(dx), Math.abs(dy)) < DRAG_START) return;
        if (press.edge) press.mode = 'resize';
        else press.mode = press.card && Math.abs(dy) > Math.abs(dx) ? 'move' : 'scroll';
        dragged = true;
        area.setPointerCapture(e.pointerId);
        root.classList.add('imt-dragging');
        if (press.mode === 'move') press.card.classList.add('imt-lifted');
        if (press.mode === 'resize') press.card.classList.add('imt-resizing');
      }
      if (press.mode === 'scroll') {
        scroller.scrollLeft = press.left - dx;
        return;
      }
      if (press.mode === 'resize') {
        const shift = Math.round(dx / col());
        let [from, to] = [press.from, press.to];
        if (press.edge === 'start') from = Math.max(todayColumn, Math.min(press.from + shift, to));
        else to = Math.min(columnCount - 1, Math.max(press.to + shift, from));
        press.days = [from, to];
        placeResized(press.card, from, to);
        return;
      }
      press.card.style.transform = `translateY(${dy}px)`;
      const from = rowCards.indexOf(press.card);
      index = Math.max(0, Math.min(rowCards.length - 1, from + Math.round(dy / rowH)));
      // The others slide to where they will be once the card is dropped here.
      reordered(press.card, index).forEach((c, row) => { if (c !== press.card) c.style.top = topOf(row); });
    });
    const release = () => {
      if (press && press.mode === 'move') drop(press.card);
      if (press && press.mode === 'resize') {
        press.card.classList.remove('imt-resizing');
        const [from, to] = press.days;
        if (from !== press.from || to !== press.to) setTriggerValue('resized', { from: dayOf(from), to: dayOf(to) });
      }
      press = null;
      root.classList.remove('imt-dragging');
    };
    // Put the card in its place here at once, then tell Python, which draws the new order.
    const drop = (card) => {
      card.classList.remove('imt-lifted');
      card.style.transform = '';
      const from = rowCards.indexOf(card);
      const to = index ?? from;
      index = null;
      const order = reordered(card, to);
      order.forEach((c, row) => { c.style.top = topOf(row); c.dataset.row = String(row); });
      rowCards.splice(0, rowCards.length, ...order);
      if (to !== from) setTriggerValue('moved', { id: card.dataset.id, index: to });
    };
    area.addEventListener('pointerup', release);
    area.addEventListener('pointercancel', release);
    area.addEventListener('click', (e) => {
      if (dragged) {
        e.stopPropagation();
        e.preventDefault();
        dragged = false;
      }
    }, true);
  });
  if (clip) {
    clip.addEventListener('wheel', (e) => {
      if (Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return;     // up and down still scroll the page
      scroller.scrollLeft += e.deltaX;
      e.preventDefault();
    }, { passive: false });
  }

  // The hover card (UI_ref H1, H2): one floating card for the whole chart, filled from the bar's
  // <template class="imt-hc-src"> (built and escaped by details.hover_html()) once the pointer has
  // rested on the bar for HOVER_DELAY ms. It sits under the bar near the pointer, or above the bar
  // when there is no room below; it never takes the pointer, and goes away on leave, press or drag.
  let float = root.querySelector('.imd-float');
  if (!float) {
    float = document.createElement('div');
    float.className = 'imd-float';
    root.appendChild(float);
  }
  let hoverTimer = null;
  const hide = () => { clearTimeout(hoverTimer); float.classList.remove('imd-shown'); };
  const show = (bar, x) => {
    const src = bar.querySelector('template.imt-hc-src');
    if (!src || root.classList.contains('imt-dragging')) return;
    float.innerHTML = src.innerHTML;
    const box = bar.getBoundingClientRect();
    const width = float.offsetWidth;
    const height = float.offsetHeight;
    const left = Math.max(8, Math.min(x - 60, window.innerWidth - width - 8));
    const below = box.bottom + 8;
    const top = below + height <= window.innerHeight - 8 ? below : Math.max(72, box.top - height - 8);
    float.style.left = `${left}px`;
    float.style.top = `${top}px`;
    float.classList.add('imd-shown');
  };
  scroller.addEventListener('scroll', hide);
  window.addEventListener('scroll', hide, { passive: true });
  scroller.addEventListener('pointerdown', hide);

  root.querySelectorAll('.imt-bar[data-id]').forEach((card) => {
    let timer = null;
    card.addEventListener('pointerenter', (e) => {
      clearTimeout(hoverTimer);
      const x = e.clientX;
      hoverTimer = setTimeout(() => show(card, x), HOVER_DELAY);
    });
    card.addEventListener('pointerleave', hide);
    card.addEventListener('click', () => {
      clearTimeout(timer);
      hide();
      timer = setTimeout(() => setTriggerValue('clicked', card.dataset.id), CLICK_DELAY);
    });
    card.addEventListener('dblclick', () => {
      clearTimeout(timer);
      const url = card.dataset.url || '';
      if (url.startsWith('https://github.com/')) window.open(url, '_blank', 'noopener');
    });
  });
}
