// Regroupement canonique EDE (affichage commun Ratios / Projets / Articles)

export const EDE_GROUPING = [
  { code: '10', label: 'Frais de mise en ?uvre', children: [
    { code: '10S1', short: 'S1', label: '?tudes, surveillance de chantier et installations temporaires', children: [
      { code: '10S1110', label: 'Ing?nierie et contr?le qualit?' },
      { code: '10S1120', label: 'Permis de construire' },
      { code: '10S1210', label: 'Transport et expedition' },
      { code: '10S1240', label: 'Transport local' },
      { code: '10S1350', label: 'Installations temporaires des services' },
      { code: '10S1410', label: 'Outillage a main' },
      { code: '10S1440', label: 'Equipements de protection individuelle (EPI)' },
      { code: '10S1450', label: 'Echafaudages' },
      { code: '10S1460', label: 'Vehicules et engins de chantier' },
    ]},
  ]},
  { code: '15', label: 'Frais de personnel', children: [
    { code: '15S2', short: 'S2', label: 'Frais de personnel', children: [
      { code: '15S2020', label: 'Alimentation' },
      { code: '15S2040', label: 'Structures de logement temporaires' },
    ]},
  ]},
  { code: '19', label: 'Charges annexes', children: [
    { code: '19S3', short: 'S3', label: 'Charges annexes', children: [
      { code: '19S3000', label: 'Charges annexes' },
    ]},
  ]},
  { code: '20', label: 'Am?nagement du site', children: [
    { code: '20G', short: 'G', label: 'Am?nagements ext?rieurs', children: [
      { code: '20G0110', label: 'Am?nagements de voirie hors-site' },
      { code: '20G1020', label: 'D?molition' },
      { code: '20G1070', label: 'Terrassement general' },
      { code: '20G2020', label: 'Aires de stationnement' },
      { code: '20G2060', label: 'Installations diverses' },
      { code: '20G2080', label: 'Amenagement paysager' },
      { code: '20G3010', label: "R?seau d'alimentation en eau" },
      { code: '20G3020', label: "R?seau d'eaux us?es et d'eaux vannes" },
      { code: '20G3030', label: "R?seau d'eaux pluviales" },
      { code: '20G3060', label: 'R?seau de combustible' },
      { code: '20G4010', label: 'R?seau ?lectrique' },
      { code: '20G4050', label: "R?seau d'?clairage" },
      { code: '20G5010', label: 'R?seau de t?l?communications' },
    ]},
  ]},
  { code: '60', label: 'Salle du Royaume', children: [
    { code: '60A', short: 'A', label: 'Infrastructure', children: [
      { code: '60A1010', label: 'Fondations standard' },
      { code: '60A1020', label: 'Fondations sp?ciales' },
      { code: '60A2010', label: 'Parois enterr?es' },
      { code: '60A4010', label: 'Dallages sur terre-plein' },
      { code: '60A4020', label: 'Dalles portees et radiers' },
    ]},
    { code: '60B', short: 'B', label: 'Superstructure et enveloppe', children: [
      { code: '60B1012', label: 'Planchers' },
      { code: '60B1020', label: 'Charpente' },
      { code: '60B2010', label: 'Murs exterieurs' },
      { code: '60B2011', label: 'Peinture ext?rieure' },
      { code: '60B2020', label: 'Fen?tres ext?rieures' },
      { code: '60B2050', label: 'Portes ext?rieures' },
      { code: '60B3010', label: 'Couverture et accessoires' },
      { code: '60B3060', label: 'Ouvertures de toit' },
    ]},
    { code: '60C', short: 'C', label: 'Am?nagements int?rieurs et finitions', children: [
      { code: '60C1010', label: 'Cloisons int?rieures' },
      { code: '60C1020', label: "Fen?tres d'int?rieur" },
      { code: '60C1030', label: "Portes d'int?rieur" },
      { code: '60C1070', label: 'Faux plafonds' },
      { code: '60C1090', label: "Accessoires d'int?rieur" },
      { code: '60C1092', label: 'Cloisonnettes et accessoires pour toilettes et douches' },
      { code: '60C2010', label: 'Finitions murs et plafonds' },
      { code: '60C2011', label: 'Finitions murs - carrelage mural' },
      { code: '60C2030', label: 'Rev?tements de sol' },
      { code: '60C2032', label: 'Rev?tements de sol - Carrelage' },
      { code: '60C2037', label: 'Rev?tements de sol - Moquette' },
    ]},
    { code: '60D', short: 'D', label: 'Services techniques', children: [
      { code: '60D1010', label: 'Ascenseurs et monte-charges' },
      { code: '60D2010', label: 'Alimentation en eau domestique' },
      { code: '60D2020', label: '?vacuation eaux us?es' },
      { code: '60D3000', label: 'Co?ts non ventilables de CVR / Installation CVR compl?te' },
      { code: '60D3060', label: 'Ventilation' },
      { code: '60D4030', label: 'Accessoires de protection incendie' },
      { code: '60D5020', label: 'Raccordement et c?blage ?lectrique du b?timent' },
      { code: '60D5030', label: 'R?seau ?lectrique du batiment (hors eclairage)' },
      { code: '60D5040', label: '?clairage' },
      { code: '60D6030', label: 'Audio-video' },
      { code: '60D7010', label: "Contr?le d'acc?s et d?tection intrusion" },
      { code: '60D7050', label: 'Alarmes incendie et equipements' },
    ]},
    { code: '60E', short: 'E', label: '?quipement et mobilier', children: [
      { code: '60E1060', label: '?quipement m?nager' },
      { code: '60E2013', label: 'Placards' },
      { code: '60E2050', label: 'Mobilier mobile' },
      { code: '60E2070', label: "Si?ges d'auditorium" },
    ]},
    { code: '60F', short: 'F', label: 'Constructions et demolition particulieres', children: [
      { code: '60F0100', label: 'B?timent livr? complet' },
      { code: '60F2010', label: 'D?contamination' },
      { code: '60F3030', label: 'D?molition selective' },
    ]},
    { code: '60G', short: 'G', label: 'Am?nagements ext?rieurs', children: [
      { code: '60G0010', label: "R?seau d'alimentation en eau" },
      { code: '60G0020', label: "R?seau d'eaux us?es et d'eaux vannes" },
      { code: '60G0030', label: "R?seau d'eaux pluviales" },
      { code: '60G0060', label: 'R?seau de combustible' },
    ]},
  ]},
];

const _CODE_INDEX = new Map();
const _SUB_INDEX = new Map();
const _SERIE_INDEX = new Map();
for (const serie of EDE_GROUPING) {
  _SERIE_INDEX.set(serie.code, serie);
  for (const sub of (serie.children || [])) {
    _SUB_INDEX.set(sub.code, { ...sub, serieCode: serie.code, serieLabel: serie.label });
    for (const item of (sub.children || [])) {
      _CODE_INDEX.set(item.code, { ...item, subCode: sub.code, subLabel: sub.label, subShort: sub.short || '', serieCode: serie.code, serieLabel: serie.label });
    }
  }
}

export function normalizeDimCode(code) {
  return String(code || '').trim().toUpperCase();
}

export function getSerieCode(code) {
  const c = normalizeDimCode(code);
  const m = c.match(/^(\d{2})/);
  return m ? m[1] : (c.slice(0, 2) || '');
}

export function getSubCode(code) {
  const c = normalizeDimCode(code);
  const m = c.match(/^(\d{2}[A-Z]\d?)/);
  if (!m) return '';
  const prefix = m[1];
  if (/^\d{2}[A-Z]\d$/.test(prefix)) return prefix; // 10S1
  if (/^\d{2}[A-Z]$/.test(prefix)) return prefix;   // 60A
  return prefix;
}

export function getGroupingInfo(code) {
  const c = normalizeDimCode(code);
  const exact = _CODE_INDEX.get(c);
  if (exact) return exact;
  const serieCode = getSerieCode(c);
  const serie = _SERIE_INDEX.get(serieCode);
  let subCode = '';
  const m1 = c.match(/^(\d{2}[A-Z]\d)/);
  if (m1) subCode = m1[1];
  else {
    const m2 = c.match(/^(\d{2}[A-Z])/);
    if (m2) subCode = m2[1];
  }
  const sub = _SUB_INDEX.get(subCode) || null;
  return {
    code: c,
    label: '',
    subCode: sub?.code || subCode,
    subLabel: sub?.label || '',
    subShort: sub?.short || '',
    serieCode: serie?.code || serieCode,
    serieLabel: serie?.label || '',
  };
}

export function formatSerieLabel(codeOrSerie) {
  const raw = String(codeOrSerie || '').trim();
  const serieCode = /^\d{2}$/.test(raw) ? raw : getSerieCode(raw);
  const serie = _SERIE_INDEX.get(serieCode);
  if (serie) return `${serie.code} - ${serie.label}`;
  return serieCode ? `Serie ${serieCode}` : '(sans serie)';
}

export function formatSubLabel(code) {
  const info = getGroupingInfo(code);
  if (info.subCode && info.subLabel) {
    const short = info.subShort || info.subCode.replace(/^\d{2}/, '');
    return `${short} - ${info.subLabel}`;
  }
  if (info.subCode) return info.subCode;
  return '';
}

export function formatCodeLabel(code, fallbackName = '') {
  const c = normalizeDimCode(code);
  const info = getGroupingInfo(c);
  const name = info.label || fallbackName || '';
  return name ? `${c} - ${name}` : c;
}

export function groupingSortKey(code) {
  const c = normalizeDimCode(code);
  const info = getGroupingInfo(c);
  return `${info.serieCode || '99'}|${info.subCode || '99'}|${c}`;
}
