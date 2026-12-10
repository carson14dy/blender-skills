// Names the Missoula house (2238 42nd St), its distance centre and its CSV view had before they were renamed. They keep opening the same things.
// This map is the only place the old words stay: a link with ?measured=<old id>, a saved project that names the old id or model file,
// a saved supplier-directory centre, and the old CSV view name all resolve here. Pure: no DOM, importable by node --test.
export const HOUSE_ID_ALIASES = { 'missoula-office': 'missoula-house' };
export const CENTRE_ALIASES = { office: 'home' };
export const VIEW_ALIASES = { office: 'priced' };

export const resolveHouseId = (id) => HOUSE_ID_ALIASES[id] ?? id;
export const resolveCentre = (id) => CENTRE_ALIASES[id] ?? id;
export const resolveView = (v) => VIEW_ALIASES[v] ?? v;
/** A house model file name saved before the rename -> the current one. */
export const resolveFileName = (name) => (typeof name === 'string' ? Object.entries(HOUSE_ID_ALIASES).reduce((n, [from, to]) => n.split(from).join(to), name) : name);
