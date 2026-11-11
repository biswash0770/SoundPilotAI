/* Shared persistence helpers, compatible with the original browser storage keys. */
(function(root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.SoundPilotData = api;
})(globalThis, function() {
  'use strict';
  const keys = {profile:'soundpilot.profile', equipment:'soundpilot.equipment.inventory.v1', checklist:'soundpilot.soundcheck.v06'};
  const defaults = {venue:'',genre:'Contemporary worship',priority:'Clear lead vocals / speech',vocals:82,bass:56,reverb:40,energy:68};
  function read(storage, key, fallback) {
    const text = storage.getItem(key);
    if (text === null) return JSON.parse(JSON.stringify(fallback));
    try { return JSON.parse(text); } catch { throw new Error('Saved data is unreadable. It has been preserved; export a backup before changing it.'); }
  }
  function save(storage, key, value) {
    const prior = storage.getItem(key);
    if (prior !== null) {
      JSON.parse(prior); // Never overwrite malformed existing data.
      if (storage.getItem(key+'.before-v06') === null) storage.setItem(key+'.before-v06', prior);
    }
    storage.setItem(key, JSON.stringify(value));
  }
  function profile(value) {
    if (!value || Array.isArray(value) || typeof value !== 'object') throw new Error('Invalid Sound DNA profile');
    const p = {...defaults,...value};
    for (const key of ['venue','genre','priority']) if (typeof p[key] !== 'string' || p[key].length > 160) throw new Error('Invalid profile text');
    for (const key of ['vocals','bass','reverb','energy']) {
      if (!['number','string'].includes(typeof p[key]) || (typeof p[key]==='string'&&!p[key].trim()) || !Number.isFinite(Number(p[key])) || Number(p[key])<0 || Number(p[key])>100) throw new Error('Preference must be between 0 and 100');
      p[key] = Number(p[key]);
    }
    return p;
  }
  function inventory(value) {
    if (!Array.isArray(value) || value.length > 200 || value.some(d=>!d || typeof d.id !== 'string' || !d.id.trim() || d.id.length>120 || (d.label !== undefined && (typeof d.label !== 'string' || d.label.length>160)))) throw new Error('Invalid equipment inventory (maximum 200 devices)');
    return value.map(d=>({...d}));
  }
  function importInventory(current, document) {
    if (!document || document.schema !== 'soundpilot.inventory.export.v1' || document.hardware_writes_enabled === true) throw new Error('Expected a SoundPilot inventory export with hardware control disabled');
    const merged = inventory(current), incoming = inventory(document.devices);
    const signature = d=>JSON.stringify([d.id,d.label||'']);
    const seen = new Set(merged.map(signature));
    for (const item of incoming) if (!seen.has(signature(item))) { merged.push(item); seen.add(signature(item)); }
    return inventory(merged);
  }
  return {keys,defaults,read,save,profile,inventory,importInventory};
});
