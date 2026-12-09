"""공유용 단일 HTML 생성. 데이터는 JSON으로 내장하고 화면은 브라우저 JS가 그린다."""
from __future__ import annotations
import html
import json
from datetime import datetime

from .model import Notice

TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>광고 공공입찰 데일리</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Outfit:wght@500;600;700&family=Noto+Sans+KR:wght@400;500;700&display=swap">
<style>
/* VOICE work: 입찰 담당자가 아침에 훑어보는 업무 게시판
   IDEA 관공서 입찰 게시판 + 마감 달력. 무엇이 언제 닫히는지가 먼저
   PICTURE 앞으로 2주의 마감 달력 띠(날짜별 공고 칸), 그 아래 공고 목록 자체
   COLOUR 하늘색 띠 #4fb3e8, 흰 바탕, 잉크 #10223a, 임박은 주황 #ff7a1a
   TYPE Outfit(숫자·제목) + Noto Sans KR(본문)
   LAYOUT 상단 띠에 제목·핵심 숫자·수집 상태, 달력 띠, 필터, 목록. 폰에서는 행이 카드로 쌓임 */
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#0b1726);--ink:light-dark(#10223a,#e8eef6);--sky:light-dark(#4fb3e8,#16466b);--skyink:light-dark(#0b1d33,#eaf4fb);--soft:light-dark(#eef6fc,#122238);--line:light-dark(#d6e2ec,#24384f);--mute:light-dark(#4b5d72,#9fb1c4);--hot:#ff7a1a;--hotink:light-dark(#b34700,#ffb27a);--ok:light-dark(#1d7a46,#6fd39b);--bad:light-dark(#c4221b,#ff8a80)}
:root[data-theme=light]{color-scheme:light}
:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
html,body{margin:0}
body{background:var(--bg);color:var(--ink);font:16px/1.55 "Noto Sans KR",system-ui,-apple-system,"Malgun Gothic",sans-serif;overflow-x:clip}
.band{padding:clamp(20px,3vw,40px) max(5vw,16px)}
.wrap{max-width:1240px;margin:0 auto}
.top{background:var(--sky);color:var(--skyink)}
.top .wrap{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:24px 40px;align-items:end}
h1{font:700 clamp(32px,4.4vw,48px)/1.05 Outfit,"Noto Sans KR",sans-serif;letter-spacing:-.02em;margin:0 0 10px;text-wrap:balance}
.sub{margin:0;font-size:15px;max-width:60ch}
.figs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.fig1{background:color-mix(in srgb,var(--bg) 88%,transparent);color:var(--ink);border-radius:10px;padding:12px 14px}
.fig1 b{display:block;font:600 clamp(28px,3.4vw,40px)/1 Outfit,sans-serif;font-variant-numeric:tabular-nums}
.fig1 span{font-size:14px;color:var(--mute)}
.fig1.hot b{color:var(--hotink)}
.meta{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:8px;align-items:center;font-size:14px}
.chip{display:inline-flex;align-items:center;gap:6px;background:var(--bg);color:var(--ink);border-radius:999px;padding:3px 10px;font-size:13px;white-space:nowrap}
.chip::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--ok)}
.chip.bad{color:var(--bad)}
.chip.bad::before{background:var(--bad)}
.chip.warn{color:var(--hotink)}
.chip.warn::before{background:var(--hot)}
.stale{background:var(--hot);color:#1b0d00;font-weight:700;padding:10px max(5vw,16px)}
h2{font:600 22px/1.2 Outfit,"Noto Sans KR",sans-serif;margin:0 0 12px}
.days{display:grid;grid-template-columns:repeat(14,minmax(0,1fr));gap:6px}
.day{border:1px solid var(--line);border-radius:8px;padding:8px 6px;min-height:104px;display:flex;flex-direction:column;gap:6px;background:var(--bg);color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.day:hover{border-color:var(--ink)}
.day.on{outline:3px solid var(--ink);outline-offset:-1px}
.day.we{background:var(--soft)}
.day small{font-size:13px;color:var(--mute);white-space:nowrap}
.day strong{font:600 18px/1 Outfit,sans-serif}
.dots{display:flex;flex-wrap:wrap;gap:3px;margin-top:auto}
.dots i{width:10px;height:10px;border-radius:2px;background:var(--sky)}
.day.soon .dots i{background:var(--hot)}
.ctl{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px}
.tabs{display:flex;border:1px solid var(--line);border-radius:10px;overflow:hidden}
.tabs button{font:inherit;font-size:15px;border:0;background:var(--bg);color:var(--ink);padding:0 14px;min-height:44px;cursor:pointer}
.tabs button[aria-pressed=true]{background:var(--ink);color:var(--bg);font-weight:700}
select,input[type=search]{font:inherit;font-size:16px;min-height:44px;border:1px solid var(--line);border-radius:10px;padding:0 10px;background:var(--bg);color:var(--ink)}
input[type=search]{flex:1 1 200px}
button:focus-visible,select:focus-visible,input:focus-visible,a:focus-visible{outline:3px solid var(--hot);outline-offset:2px}
.cnt{font-size:14px;color:var(--mute);margin:0 0 6px}
.reset{font:inherit;font-size:14px;border:0;background:none;color:var(--ink);text-decoration:underline;cursor:pointer;min-height:44px}
table{width:100%;border-collapse:collapse}
th{font-size:13px;font-weight:500;color:var(--mute);text-align:left;border-bottom:2px solid var(--ink);padding:8px 8px;white-space:nowrap}
.src{font-size:13px;color:var(--mute);white-space:nowrap}
td{border-bottom:1px solid var(--line);padding:12px 8px;vertical-align:top;font-size:15px}
td.t a{color:var(--ink);font-weight:700;text-decoration:none}
td.t a:hover{text-decoration:underline}
.org{font-size:14px;color:var(--mute);margin-top:2px}
.num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.nw{white-space:nowrap;font-variant-numeric:tabular-nums}
.q{font-size:14px;color:var(--mute)}
.dd{display:inline-block;min-width:58px;text-align:center;font:600 15px/1 Outfit,sans-serif;padding:7px 6px;border-radius:6px;background:var(--soft);white-space:nowrap}
.dd.u{background:var(--hot);color:#1b0d00}
.dd.x{background:transparent;color:var(--mute);border:1px solid var(--line)}
.b{display:inline-block;font-size:12px;font-weight:700;border-radius:4px;padding:1px 6px;margin-left:6px;vertical-align:2px;white-space:nowrap}
.b.new{background:var(--ink);color:var(--bg)}
.b.chg{border:1px solid var(--hotink);color:var(--hotink)}
.b.cxl{background:var(--bad);color:#fff}
.empty{padding:28px 0;color:var(--mute)}
.links{background:var(--soft)}
.links ul{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:8px 24px}
.links a{color:var(--ink);display:inline-block;padding:8px 0}
.note{font-size:14px;color:var(--mute);margin:14px 0 0}
.sig{list-style:none;padding:0;margin:0}
.sig li{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 14px;padding:12px 0;border-bottom:1px solid var(--line)}
.sig a{color:var(--ink);font-weight:700;text-decoration:none}
.sig a:hover{text-decoration:underline}
.sig .lead{font-size:15px;color:var(--mute);margin:0 0 8px;max-width:72ch}
@media(max-width:900px){.top .wrap{grid-template-columns:minmax(0,1fr)}.days{grid-template-columns:repeat(7,minmax(0,1fr))}}
@media(max-width:600px){.tabs{width:100%}.tabs button{flex:1 1 auto;white-space:nowrap;padding:0 8px;font-size:14px}.figs{gap:8px}.fig1{padding:10px}.day{min-height:78px;padding:6px 4px}.day strong{font-size:15px}table{font-size:13px}.stack thead{display:none}.stack tr{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 12px;padding:12px 0;border-bottom:1px solid var(--line)}.stack td{border:0;padding:0}.stack td.c1{grid-row:1/span 5}.stack td:not(.c1){grid-column:2}.stack td.hide-s,.stack td.none{display:none}.stack td.num{text-align:left}.stack td.mk .org{display:inline;margin-left:6px}.stack td.num::before{content:'추정가격 ';color:var(--mute);font-size:13px}.stack td.nw::before{content:'마감 ';color:var(--mute);font-size:13px}.stack td.src::before{content:'출처 '}}
@media(prefers-reduced-motion:no-preference){.day{transition:border-color .15s}}
</style>
</head>
<body>
<header class="top band">
<div class="wrap">
<div>
<h1>광고 공공입찰 데일리</h1>
<p class="sub">서울·6개 광역시·세종의 옥외·방송·모바일 광고 입찰과 전국 기관의 광고대행 공고를 나라장터, 온비드, 교통공사 게시판에서 매일 아침 모읍니다. 민간 입찰(누리장터)은 전국을 따로 모읍니다.</p>
</div>
<div class="figs" aria-live="polite">
<div class="fig1"><b id="fOpen">0</b><span>진행 중</span></div>
<div class="fig1"><b id="fNew">0</b><span>오늘 신규</span></div>
<div class="fig1 hot"><b id="fSoon">0</b><span>3일 안에 마감</span></div>
</div>
<div class="meta"><span>마지막 갱신 <b>__GEN__</b></span>__CHIPS__</div>
</div>
</header>
<div class="stale" id="stale" hidden></div>
<section class="band">
<div class="wrap">
<h2>앞으로 2주 마감 일정</h2>
<div class="days" id="days"></div>
</div>
</section>
<section class="band" style="padding-top:0">
<div class="wrap">
<div class="ctl">
<div class="tabs" role="group" aria-label="보기">
<button type="button" id="tOpen" data-tab="open" aria-pressed="true">진행 중</button>
<button type="button" id="tPriv" data-tab="private" aria-pressed="false">민간(누리장터)</button>
<button type="button" id="tClosed" data-tab="closed" aria-pressed="false">마감</button>
<button type="button" id="tSus" data-tab="suspect" aria-pressed="false">제외 의심</button>
</div>
<select id="fRegion" aria-label="지역"><option value="">전체 지역</option></select>
<select id="fMedia" aria-label="매체"><option value="">전체 매체</option><option>옥외</option><option>방송</option><option>모바일·디지털</option><option>기타</option></select>
<select id="fKind" aria-label="유형"><option value="">전체 유형</option><option>사업권</option><option>대행 용역</option><option>민간</option></select>
<input type="search" id="fQ" placeholder="공고명·기관 검색" aria-label="검색">
</div>
<p class="cnt"><span id="cnt"></span> <button type="button" class="reset" id="reset" hidden>필터 해제</button></p>
<table class="stack">
<thead><tr><th>마감</th><th>공고명 / 발주기관</th><th>매체·유형</th><th class="num">추정가격</th><th>마감일시</th><th>참가자격·방식</th><th>출처</th></tr></thead>
<tbody id="rows"></tbody>
</table>
<p class="empty" id="empty" hidden>조건에 맞는 공고가 없습니다.</p>
</div>
</section>
__SIG__<section class="band links">
<div class="wrap">
<h2>직접 확인</h2>
<ul>__LINKS__</ul>
<p class="note">__NOTE__공고 내용은 반드시 원문으로 확인하세요. 추정가격이 없는 공고(사업권 등)는 '-'로 표시합니다. 제외 의심은 영상 제작·인쇄·상가 임대·분양대행처럼 광고 매체가 아닐 가능성이 큰 공고입니다. '전국'은 지역이 정해지지 않은 전국 기관(언론진흥재단·자조금·대학 등)의 광고대행 공고이며, 다른 시·도 기관의 공고는 넣지 않습니다. 민간(누리장터)은 지역 제한 없이 전국 공고를 보여 주며, 주소로 지역을 알 수 없으면 '그 외'로 표시합니다. 민간 공고 제목은 공고문(PDF) 파일로 연결됩니다.</p>
</div>
</section>
<script type="application/json" id="data">__DATA__</script>
<script>
{
const D = JSON.parse(document.getElementById('data').textContent);
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pdt = s => { if (!s) return null; const m = s.match(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})/); return m ? new Date(+m[1], m[2]-1, +m[3], +m[4], +m[5]) : null; };
const now = new Date();
const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
const dayDiff = s => { const d = pdt(s); if (!d) return null; return Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - today) / 864e5); };
const key = d => d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0') + '-' + String(d.getDate()).padStart(2,'0');
const WD = ['일','월','화','수','목','금','토'];
const won = v => v == null ? '-' : v >= 1e8 ? (v/1e8).toFixed(1).replace(/\.0$/,'') + '억' : Math.round(v/1e4).toLocaleString('ko-KR') + '만';
const isClosed = r => r.status === '취소' || (r.close ? pdt(r.close) < now : (r.open && pdt(r.open) < now));
const tabOf = r => r.suspect ? 'suspect' : isClosed(r) ? 'closed' : r.source === '누리장터' ? 'private' : 'open';
const st = {tab:'open', day:'', region:'', media:'', kind:'', q:''};

const gen = pdt(D.generated_at);
if (gen && now - gen > 26*3600e3) { $('stale').hidden = false; $('stale').textContent = '갱신이 멈췄을 수 있습니다 (마지막 갱신: ' + D.generated_at + '). 담당자에게 알려 주세요.'; }

const open = D.rows.filter(r => tabOf(r) === 'open');
$('fOpen').textContent = open.length;
$('fNew').textContent = D.rows.filter(r => r.new && tabOf(r) !== 'suspect').length;
$('fSoon').textContent = open.filter(r => { const n = dayDiff(r.close); return n != null && n <= 3; }).length;
[...new Set(D.rows.map(r => r.region).filter(Boolean))].sort().forEach(v => { const o = document.createElement('option'); o.textContent = v; $('fRegion').append(o); });

function drawDays() {
  let h = '';
  for (let i = 0; i < 14; i++) {
    const d = new Date(today); d.setDate(d.getDate() + i);
    const k = key(d), n = open.filter(r => r.close && r.close.startsWith(k)).length;
    const cls = ['day', i <= 3 ? 'soon' : '', d.getDay() % 6 === 0 ? 'we' : '', st.day === k ? 'on' : ''].join(' ');
    h += '<button type="button" class="' + cls + '" data-k="' + k + '" aria-label="' + (d.getMonth()+1) + '월 ' + d.getDate() + '일 마감 ' + n + '건">'
      + '<small>' + (i === 0 ? '오늘' : WD[d.getDay()]) + '</small><strong>' + (d.getMonth()+1) + '.' + d.getDate() + '</strong>'
      + '<span class="dots">' + '<i></i>'.repeat(Math.min(n, 12)) + '</span></button>';
  }
  $('days').innerHTML = h;
}

function ddTag(r) {
  if (r.status === '취소') return '<span class="dd x">취소</span>';
  const n = dayDiff(r.close);
  if (n == null) return '<span class="dd">미정</span>';
  if (isClosed(r)) return '<span class="dd x">마감</span>';
  return '<span class="dd' + (n <= 3 ? ' u' : '') + '">' + (n === 0 ? 'D-day' : 'D-' + n) + '</span>';
}

function draw() {
  const q = st.q.trim().toLowerCase();
  let rs = D.rows.filter(r => tabOf(r) === st.tab
    && (!st.region || r.region === st.region)
    && (!st.media || (r.media || []).includes(st.media))
    && (!st.kind || r.kind === st.kind)
    && (!st.day || (r.close && r.close.startsWith(st.day)))
    && (!q || (r.title + ' ' + r.org).toLowerCase().includes(q)));
  const far = st.tab === 'closed' ? -1 : 1;
  rs.sort((a, b) => (a.close ? 0 : 1) - (b.close ? 0 : 1) || far * String(a.close).localeCompare(String(b.close)));
  $('rows').innerHTML = rs.map(r => {
    const badges = (r.new ? '<span class="b new">NEW</span>' : '') + (r.status === '정정' ? '<span class="b chg">정정</span>' : '') + (r.status === '취소' ? '<span class="b cxl">취소</span>' : '');
    const t = r.url ? '<a href="' + esc(r.url) + '" target="_blank" rel="noopener">' + esc(r.title) + '</a>' : esc(r.title);
    const cl = pdt(r.close);
    const when = cl ? (cl.getMonth()+1) + '.' + cl.getDate() + ' (' + WD[cl.getDay()] + ')' + ((cl.getHours() || cl.getMinutes()) && !(cl.getHours() === 23 && cl.getMinutes() === 59) ? ' ' + String(cl.getHours()).padStart(2,'0') + ':' + String(cl.getMinutes()).padStart(2,'0') : '') : '-';
    return '<tr><td class="c1">' + ddTag(r) + '</td>'
      + '<td class="t">' + t + badges + '<div class="org">' + esc(r.org) + (r.region ? ' (' + esc(r.region) + ')' : '') + '</div></td>'
      + '<td class="mk">' + esc((r.media || []).join('·')) + '<div class="org">' + esc(r.kind || '') + '</div></td>'
      + '<td class="num' + (r.price == null ? ' none' : '') + '">' + won(r.price) + '</td>'
      + '<td class="nw">' + when + '</td>'
      + '<td class="q hide-s">' + esc(r.qual) + '</td>'
      + '<td class="src">' + esc(r.source) + '</td></tr>';
  }).join('');
  $('empty').hidden = rs.length > 0;
  $('cnt').textContent = rs.length + '건' + (st.day ? ' · ' + st.day.slice(5).replace('-', '.') + ' 마감' : '');
  $('reset').hidden = !(st.day || st.region || st.media || st.kind || st.q);
  document.querySelectorAll('.tabs button').forEach(b => b.setAttribute('aria-pressed', b.dataset.tab === st.tab));
  drawDays();
}

$('days').addEventListener('click', e => { const b = e.target.closest('.day'); if (!b) return; st.day = st.day === b.dataset.k ? '' : b.dataset.k; st.tab = 'open'; draw(); });
document.querySelectorAll('.tabs button').forEach(b => b.addEventListener('click', () => { st.tab = b.dataset.tab; if (st.tab !== 'open') st.day = ''; draw(); }));
[['fRegion','region'],['fMedia','media'],['fKind','kind']].forEach(([id,k]) => $(id).addEventListener('change', e => { st[k] = e.target.value; draw(); }));
$('fQ').addEventListener('input', e => { st.q = e.target.value; draw(); });
$('reset').addEventListener('click', () => { Object.assign(st, {day:'', region:'', media:'', kind:'', q:''}); ['fRegion','fMedia','fKind','fQ'].forEach(id => $(id).value = ''); draw(); });
draw();
}
</script>
</body>
</html>
"""


def _safe_url(u: str) -> str:
    return u if isinstance(u, str) and u.lower().startswith(("http://", "https://")) else ""


def _row(n: Notice, gen_day: str) -> dict:
    return {
        "uid": n.uid, "title": n.title, "org": n.org, "region": n.region, "media": n.media, "kind": n.kind,
        "price": n.price, "close": n.close, "open": n.open_, "posted": n.posted, "status": n.status, "qual": n.qual,
        "source": n.source, "url": _safe_url(n.url), "new": n.first_seen == gen_day, "suspect": n.suspect,
    }


def _signals_html(signals: list[dict], gen_day: str) -> str:
    """재입찰 예고(원가조사 계약) 칸. 최근 90일 건이 없으면 칸을 그리지 않는다."""
    if not signals:
        return ""
    e = html.escape
    items = []
    for s in signals:
        d = (s.get("date") or "")[:10]
        md = f"{int(d[5:7])}.{int(d[8:10])}" if len(d) == 10 else "-"
        url = _safe_url(s.get("url", ""))
        t = e(s.get("title") or "")
        t = f'<a href="{e(url)}" target="_blank" rel="noopener">{t}</a>' if url else f"<b>{t}</b>"
        amt = s.get("amount")
        money = "" if not amt else (f"{amt / 1e8:.1f}".rstrip("0").rstrip(".") + "억" if amt >= 1e8 else f"{round(amt / 1e4):,}만")
        meta = " · ".join(x for x in [s.get("org"), money, s.get("who")] if x)
        badge = '<span class="b new">NEW</span>' if s.get("first_seen") == gen_day else ""
        items.append(f'<li><span class="dd">{md}</span><div>{t}{badge}<div class="org">{e(meta)}</div></div></li>')
    return ('<section class="band" style="padding-top:0"><div class="wrap"><h2>재입찰 예고 — 원가조사 계약</h2>'
            '<p class="lead">광고 사업권을 다시 입찰하기 전에 기관이 적정 광고료를 산정하는 계약입니다(나라장터 계약정보, 최근 90일). '
            '2025~2026년 사례에서는 이 계약 뒤 2~6주 안에 온비드 개찰이 있었습니다. 날짜는 계약일입니다.</p>'
            f'<ul class="sig">{"".join(items)}</ul></div></section>')


def render(notices: list[Notice], status: dict[str, str], links: list[dict], generated_at: datetime,
           note: str = "", signals: list[dict] | None = None) -> str:
    gen = generated_at.strftime("%Y-%m-%d %H:%M")
    data = {"generated_at": gen, "rows": [_row(n, generated_at.date().isoformat()) for n in notices]}
    js = json.dumps(data, ensure_ascii=False).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    def tone(v: str) -> str:
        return "" if v == "정상" else " warn" if v.startswith("미수집") else " bad"
    chips = "".join(
        f'<span class="chip{tone(v)}" title="{html.escape(v)}">{html.escape(k)}'
        f'{"" if v == "정상" else " · " + html.escape(v)}</span>' for k, v in status.items())
    lis = "".join(
        f'<li><a href="{html.escape(_safe_url(l.get("url", "")))}" target="_blank" rel="noopener">'
        f'{html.escape(l.get("name", ""))}</a></li>' for l in links)
    return (TEMPLATE.replace("__GEN__", gen).replace("__CHIPS__", chips).replace("__LINKS__", lis)
            .replace("__NOTE__", html.escape(note) + (" " if note else ""))
            .replace("__SIG__", _signals_html(signals or [], generated_at.date().isoformat())).replace("__DATA__", js))
