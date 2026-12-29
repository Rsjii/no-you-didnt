// The cat. It hears "done" and looks at you. look: -1..1 left to right, down: -1..1, lid: 0 open .. 1 shut, happy: closed smiling eyes
export function cat({ look = 0, down = 0, lid = .35, happy = false } = {}) {
  const eye = (x, tilt) => happy
    ? `<path d="M${x - 30} 122q30 -34 60 0" fill="none" stroke="#ffe27a" stroke-width="9" stroke-linecap="round"/>`
    : `<clipPath id="e${x}"><ellipse cx="${x}" cy="116" rx="35" ry="32"/></clipPath><g clip-path="url(#e${x})"><rect x="${x - 40}" y="80" width="80" height="80" fill="#fff6cf"/>
       <ellipse cx="${x + look * 17}" cy="${118 + down * 10}" rx="13" ry="19" fill="#111"/><circle cx="${x + look * 17 + 5}" cy="${111 + down * 10}" r="4.5" fill="#fff"/>
       <rect x="${x - 50}" y="${20 + lid * 62}" width="100" height="64" fill="#111" transform="rotate(${tilt} ${x} 116)"/></g><ellipse cx="${x}" cy="116" rx="36" ry="33" fill="none" stroke="#111" stroke-width="4"/>`
  const whisker = (y, d) => `<path d="M42 ${y}L-8 ${y + d}M218 ${y}L268 ${y + d}" stroke="#111" stroke-width="4" stroke-linecap="round"/>`
  return `<g>${whisker(150, -6)}${whisker(166, 8)}
    <path d="M22 215C8 150 14 82 28 22Q34 4 50 16L98 56Q130 48 162 56L210 16Q226 4 232 22C246 82 252 150 238 215Z" fill="#111"/>
    <path d="M42 44L48 34L76 62Q58 68 47 82Z" fill="#e58a8a"/><path d="M218 44L212 34L184 62Q202 68 213 82Z" fill="#e58a8a"/>
    ${eye(82, 9)}${eye(178, -9)}<path d="M121 154h18l-9 11z" fill="#e58a8a"/><path d="M130 165v7M130 172q-9 9 -17 1M130 172q9 9 17 1" stroke="#777" stroke-width="3" fill="none" stroke-linecap="round"/></g>`
}
export const paw = (x, y) => `<g transform="translate(${x} ${y})"><rect width="58" height="40" rx="20" fill="#111"/><path d="M20 24v12M38 24v12" stroke="#444" stroke-width="3" stroke-linecap="round"/></g>`
