// Cloudflare Pages Function: resolves literal /hub/${hub}, .html suffix, or unknown hub aliases cleanly.
const HUB_ALIASES = new Set([
  'latest-jobs', 'admit-card', 'results', 'answer-key', 'central-govt-jobs',
  'ssc-jobs', 'railway-jobs', 'upsc-jobs', 'bank-jobs', 'police-defence-jobs',
  'teaching-jobs', 'state-psc-jobs', 'engineering-je-govt-jobs', 'medical-nursing-govt-jobs',
  'court-legal-jobs', 'apprentice-govt-jobs', 'psu-govt-jobs', 'research-faculty-jobs',
  'closing-soon-jobs', '10th-pass-govt-jobs', '12th-pass-govt-jobs', 'iti-diploma-govt-jobs',
  'graduate-govt-jobs', 'up-govt-jobs', 'bihar-govt-jobs', 'odisha-govt-jobs',
  'rajasthan-govt-jobs', 'mp-govt-jobs', 'delhi-govt-jobs', 'haryana-govt-jobs',
  'maharashtra-govt-jobs', 'karnataka-govt-jobs', 'tamil-nadu-govt-jobs',
  'telangana-govt-jobs', 'andhra-pradesh-govt-jobs', 'kerala-govt-jobs',
  'gujarat-govt-jobs', 'west-bengal-govt-jobs', 'jharkhand-govt-jobs',
  'punjab-govt-jobs', 'assam-govt-jobs', 'chhattisgarh-govt-jobs', 'uttarakhand-govt-jobs'
]);

export async function onRequest(context) {
  const res = await context.next();
  if (res.status !== 404) return res;

  const reqUrl = new URL(context.request.url);
  const rawParam = Array.isArray(context.params.slug) ? context.params.slug[0] : (context.params.slug || '');
  let decoded = String(rawParam);
  try { decoded = decodeURIComponent(decoded); } catch { /* keep raw */ }
  const clean = decoded.replace(/\.html$/i, '').trim();

  if (clean.includes('${') || clean === '' || clean === 'hub') {
    return Response.redirect(reqUrl.origin + '/hub/latest-jobs', 301);
  }
  if (HUB_ALIASES.has(clean)) {
    return Response.redirect(reqUrl.origin + '/hub/' + clean, 301);
  }
  return Response.redirect(reqUrl.origin + '/hub/latest-jobs', 301);
}
