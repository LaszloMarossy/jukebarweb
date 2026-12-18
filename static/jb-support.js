/* "Like JukeBar?" link + pop-up (user, 2026-12-18).
   Only on jukebars.com pages, never in the apps, their WiFi pages or the kiosk (store rules:
   a developer tip inside an app must be an in-app purchase).
   The pop-up says what support is for: the map and genre profiles (a free community extra, not
   part of the paid apps) and concertsnearby.com (free).
   Use: <script src="/static/jb-support.js" defer></script>, plus an optional
   <div id="jb-support-slot"></div> where the link goes (inside <footer>: a plain inline link) (else it goes at the end of the page);
   data-float on the script tag = a small pill in the top-right corner instead (the map page).
   Any element with data-jb-support opens the pop-up too.
   window.jbSupportHide(true|false) hides/shows the link (guest page: hidden for Soundtrack songs). */
(function () {
  const ME = document.currentScript;   // null later, inside DOMContentLoaded
  // Leave a link empty and its button is not shown.
  const LINKS = {
    // Test-mode Stripe Payment Link (2026-12-18). Shown only with ?support=preview until the
    // live setup (tax/invoicing) is settled — then set SUPPORT_LIVE = true with the live link + QR.
    support:  'https://buy.stripe.com/test_bJe00ld5l1fTfLW7pH5EY00',
    supportQr: '/static/brand/support-qr-test.svg',
    appStore: '',   // JukeBar on the App Store
    play:     '',   // JukeBar on Google Play
    cnb:      'https://concertsnearby.com',
  };

  const SUPPORT_LIVE = false;
  const preview = (() => {
    try {
      if (new URLSearchParams(location.search).get('support') === 'preview') sessionStorage.setItem('jbSupportPreview', '1');
      return sessionStorage.getItem('jbSupportPreview') === '1';
    } catch (e) { return false; }
  })();
  if (!SUPPORT_LIVE && !preview) { LINKS.support = ''; LINKS.supportQr = ''; }

  const css = `
  .jbs-link { display:block; text-align:center; margin:18px auto 22px; background:none; border:none;
    color:#ffd47a; font:600 15px/1.3 'DM Sans',system-ui,-apple-system,sans-serif; cursor:pointer;
    text-decoration:underline; text-underline-offset:3px; opacity:.9; }
  .jbs-link.float { position:fixed; top:80px; right:12px; z-index:900; margin:0; text-decoration:none;
    background:rgba(20,20,20,.85); border:1.5px solid #ffd47a; border-radius:40px; padding:7px 14px; font-size:14px; }
  .jbs-link.inline { display:inline; margin:0; padding:0; font:inherit; color:var(--coral,#fda185); text-decoration:none; opacity:1; }
  .jbs-link.inline:hover { text-decoration:underline; }
  .jbs-link.hidden { display:none; }
  #jbs-ov { position:fixed; inset:0; background:rgba(0,0,0,.72); display:none; z-index:2000;
    align-items:center; justify-content:center; padding:16px; }
  #jbs-ov.open { display:flex; }
  .jbs-panel { background:#1e1e1e; color:#f0ece8; width:min(100%,480px); max-height:90dvh; overflow-y:auto;
    border-radius:18px; padding:20px 22px 22px; box-sizing:border-box;
    font:16px/1.5 'DM Sans',system-ui,-apple-system,sans-serif; }
  .jbs-head { display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; }
  .jbs-title { font-size:22px; font-weight:800; color:#ffd47a; }
  .jbs-x { background:none; border:none; color:#aaa; font-size:22px; cursor:pointer; padding:4px 8px; }
  .jbs-panel h3 { color:#fda185; font-size:17px; margin:16px 0 4px; }
  .jbs-panel p { margin:0 0 8px; color:#eee; }
  .jbs-btns { display:flex; flex-direction:column; gap:10px; margin-top:16px; }
  .jbs-btn { display:block; text-align:center; text-decoration:none; border-radius:40px; padding:12px 16px;
    font-weight:700; font-size:16px; }
  .jbs-btn.main { background:#fda185; color:#000; }
  .jbs-btn.alt { border:1.5px solid #ffd47a; color:#ffd47a; }
  .jbs-qr { display:flex; flex-direction:column; align-items:center; gap:6px; margin-top:4px; }
  .jbs-qr img { width:140px; height:140px; background:#fff; border-radius:8px; padding:6px; }
  .jbs-qr span { font-size:13px; color:#aaa; }
  @media (pointer:coarse) and (max-width:600px) { .jbs-qr { display:none; } }
  .jbs-small { font-size:13px; color:#aaa; margin-top:14px; }`;

  const btn = (href, cls, text) => href
    ? `<a class="jbs-btn ${cls}" href="${href}" target="_blank" rel="noopener">${text}</a>` : '';

  function build() {
    const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

    const me = ME || document.querySelector('script[src*="jb-support.js"]');
    const link = document.createElement('button');
    link.type = 'button'; link.id = 'jbs-link';
    const slot = document.getElementById('jb-support-slot');
    link.className = 'jbs-link' + (me && me.hasAttribute('data-float') ? ' float'
                                 : slot && slot.closest('footer') ? ' inline' : '');
    link.textContent = link.classList.contains('inline') ? '♥ Like & Support!' : '♥ Like JukeBar?';
    link.onclick = open;
    (slot || document.body).appendChild(link);
    // Any element with data-jb-support opens the pop-up (header menu: "(support our free community features!)").
    document.querySelectorAll('[data-jb-support]').forEach(el =>
      el.addEventListener('click', e => { e.preventDefault(); open(); }));

    const ov = document.createElement('div');
    ov.id = 'jbs-ov';
    ov.innerHTML = `<div class="jbs-panel" role="dialog" aria-label="Like JukeBar?">
      <div class="jbs-head"><span class="jbs-title">Like JukeBar?</span>
        <button class="jbs-x" aria-label="Close">✕</button></div>
      <p>Thank you! JukeBar is made by a small independent team.</p>
      <h3>The music map</h3>
      <p>The map of JukeBar bars and their music styles is a free community extra — not part of
        what the apps are sold for. Bars can list themselves on it and see what kind of music they play.
        We keep it running as long as we can; support helps pay for its servers and music data.</p>
      <h3>concertsnearby.com</h3>
      <p>Our other project, completely free. Artists and venues can put up their tour dates, and
        listeners in those places can listen to the music of the bands playing there soon — so they can
        hear the music and choose which local concerts to go to, instead of never knowing about the
        bands and missing the shows. It helps music discovery, and helps touring bands reach the people
        who may like their music.</p>
      <h3>JukeBar itself</h3>
      <p>JukeBar is a one-time purchase — no subscription. Support also goes into ongoing development,
        help for the people using the apps, and new features you'd like to see.</p>
      <div class="jbs-btns">
        ${btn(LINKS.support, 'main', '☕ Support the community features')}
        ${LINKS.supportQr ? `<div class="jbs-qr"><img src="${LINKS.supportQr}" alt="QR code for the support page"><span>or scan with your phone</span></div>` : ''}
        ${btn(LINKS.cnb, 'alt', '🎸 Visit concertsnearby.com')}
        ${btn(LINKS.appStore, 'alt', '⭐ Rate JukeBar on the App Store')}
        ${btn(LINKS.play, 'alt', '⭐ Rate JukeBar on Google Play')}
      </div>
      ${LINKS.support ? '<p class="jbs-small">Support is a voluntary contribution to the makers, not a charity donation, and it never goes to the bar. To tip the bar, use its own Tip button.</p>' : ''}
    </div>`;
    document.body.appendChild(ov);
    ov.addEventListener('click', e => { if (e.target === ov) close(); });
    ov.querySelector('.jbs-x').onclick = close;
    document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
  }
  function open()  { document.getElementById('jbs-ov').classList.add('open'); }
  function close() { document.getElementById('jbs-ov').classList.remove('open'); }

  window.jbSupportHide = hide => {
    const l = document.getElementById('jbs-link');
    if (l) l.classList.toggle('hidden', !!hide);
    if (hide) close();
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build);
  else build();
})();
