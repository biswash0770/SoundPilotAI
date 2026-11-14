/* Local read-only measurement polling. No audio or mixer commands are sent. */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  let active = false, generation = 0, timer, controller, lastSequence = -1;
  function badge(text, stale = true) {
    el('liveBadge').textContent = text;
    el('liveBadge').className = `tag ${stale ? 'warn' : 'fine'}`;
    el('rows').style.opacity = stale ? '.45' : '1';
  }
  function pause(message = 'Display paused. Python capture continues until Ctrl+C in its terminal.') {
    active = false; generation++; clearTimeout(timer); controller?.abort();
    el('connectLive').disabled = false; el('disconnectLive').disabled = true;
    badge('PAUSED · HISTORICAL'); el('liveStatus').textContent = message;
    window.dispatchEvent(new CustomEvent('soundpilot:status',{detail:{status:'paused',stale:true}}));
  }
  async function poll(epoch) {
    if (!active || epoch !== generation) return;
    controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 2000);
    try {
      const options={signal:controller.signal,cache:'no-store'};
      const response = await (window.SoundPilotConnection?window.SoundPilotConnection.request('/api/state',options):fetch('/api/state',options));
      if (!response.ok) throw new Error(`Measurement service returned HTTP ${response.status}`);
      const state = await response.json();
      if (!active || epoch !== generation) return;
      if (!['0.6.0','0.7.0','0.8.0','0.9.0','0.9.1','0.9.2','0.9.3'].includes(state.version) || state.mixer_control !== 'disabled') throw new Error('Unsupported measurement service');
      window.dispatchEvent(new CustomEvent('soundpilot:status',{detail:state}));
      const m = state.measurement;
      const replay = state.source === 'demo_replay';
      badge(state.stale ? `${state.status.toUpperCase()} · STALE` : replay ? 'DEMO REPLAY · FRESH' : 'LIVE INPUT · FRESH', state.stale);
      el('liveStatus').textContent = `${replay ? 'Synthetic WAV replay — no hardware audio' : 'Local Python audio capture'} · ${state.status} · block ${state.sequence} · age ${state.age_ms ?? 'unknown'} ms · dropped blocks ${state.dropped_blocks} · capture warnings ${state.capture_warnings}. ${state.event}`;
      if (m && state.sequence !== lastSequence) {
        if (!Array.isArray(m.channels) || !m.channels.length || m.channels.length > 32 ||
            !m.channels.every(c => Number.isFinite(c.peak_dbfs) && Number.isFinite(c.rms_dbfs))) throw new Error('Invalid channel measurements');
        window.dispatchEvent(new CustomEvent('soundpilot:measurement', {detail:m}));
        lastSequence = state.sequence;
        el('notice').textContent = replay ? 'Showing synthetic demo data from the local service.' : 'Showing measurements from the explicitly selected Python input.';
      }
      el('liveDiagnostics').textContent = state.stale ? 'No fresh audio evidence. Displayed channel values are historical; do not use them for live decisions.' :
        (m?.diagnostics || []).map(d => `Input ${d.channel}: ${d.message}`).join(' ') || 'No additional input-level flags in this block. This does not establish acoustic quality or safe room loudness.';
    } catch (error) {
      if (!active || epoch !== generation) return;
      badge('DISCONNECTED · HISTORICAL');
      el('liveStatus').textContent = `${error.message}. Check Dashboard backend settings and start Python with --ui-origin matching the Live Server address; retrying while connected.`;
      el('liveDiagnostics').textContent = 'No current measurements. Any displayed levels are historical.';
      window.dispatchEvent(new CustomEvent('soundpilot:status',{detail:{status:'disconnected',stale:true}}));
    } finally {
      clearTimeout(timeout);
      if (active && epoch === generation) timer = setTimeout(() => poll(epoch), document.hidden ? 1000 : 250);
    }
  }
  el('connectLive').onclick = () => {
    if (active) return;
    active = true; lastSequence = -1; const epoch = ++generation;
    el('connectLive').disabled = true; el('disconnectLive').disabled = false;
    poll(epoch);
  };
  el('disconnectLive').onclick = () => pause();
  window.addEventListener('soundpilot:offline', () => {
    pause('Saved measurement file selected. Live updates paused. Python capture may still be running.');
    el('liveBadge').textContent = 'OFFLINE FILE'; el('rows').style.opacity = '1';
    el('liveDiagnostics').textContent = '';
  });
  window.addEventListener('pagehide', () => pause());
  window.addEventListener('soundpilot:backendchange',()=>pause('Backend changed. Reconnect measurements when ready.'));
})();
