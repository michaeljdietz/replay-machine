{
  const $ = (i) => document.getElementById(i),
    keep = (k, v) => {
      try {
        if (v === undefined) return localStorage.getItem(k);
        localStorage.setItem(k, v);
      } catch (e) {}
    },
    COLOR = {
      red: '#e8322b',
      yellow: '#ffc531',
      blue: '#2f6fe0',
      green: '#2fa84f',
      white: '#f4f0ea',
      black: '#3a3338',
      orange: '#ff7a1f',
      purple: '#8a4fd0',
      pink: '#f060a8',
    };
  const FIRST = [
    [0.16, 0.4, 0.3],
    [0.49, 0.4, 0.3],
    [0.83, 0.56, 0.33],
  ];
  let L = FIRST,
    fixing = false,
    ws = null,
    st = {},
    games = [],
    me = +keep('player') || 1,
    held = new Set(),
    pipe = null,
    ac = null,
    vol = null,
    muted = false,
    last = 0,
    pic = '',
    tries = 0,
    frames = 0;
  // ---- the door
  async function door() {
    let q;
    try {
      q = await (await fetch('/me')).json();
    } catch (e) {
      $('dp').textContent = 'The cab does not answer. Is it on?';
      return setTimeout(door, 3000);
    }
    if (q.ok) return enter();
    $('dp').textContent = q.first ? 'Pick a four-digit PIN for this page.' : 'Enter the PIN.';
    $('go').textContent = q.first ? 'Use this PIN' : 'Come in';
    $('pw').hidden = $('go').hidden = $('dw').hidden = false;
  }
  $('door').addEventListener('submit', async (e) => {
    e.preventDefault();
    $('no').textContent = '';
    try {
      const r = await (
        await fetch('/enter', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ pin: $('pw').value.trim() }),
        })
      ).json();
      if (r.ok) {
        sound();
        enter();
      } else $('no').textContent = r.no || 'That did not work.';
    } catch (x) {
      $('no').textContent = 'The cab does not answer.';
    }
  });
  function enter() {
    $('door').hidden = true;
    $('pw').value = '';
    load();
    go();
  }
  // ---- which page: the address says it, so the phone's own back gesture works
  let want = false,
    all = null;
  const el = (t, c, x) => {
      const e = document.createElement(t);
      if (c) e.className = c;
      if (x !== undefined) e.textContent = x;
      return e;
    },
    nice = (t) => {
      const s = (t || '').toLowerCase();
      return (s.charAt(0).toUpperCase() + s.slice(1)).replace(
        /\b(ip|pin|dns|usb|mb|gb|wi-fi|http|a to z)\b/gi,
        (q) =>
          q.toLowerCase() == 'wi-fi' ? 'Wi-Fi' : q.toLowerCase() == 'a to z' ? 'A to Z' : q.toUpperCase(),
      );
    };
  function go() {
    if (!$('door').hidden) return;
    const w = location.hash.slice(1),
      play = w == 'play';
    $('app').hidden = !play;
    $('desk').hidden = play;
    menu(false);
    want = play;
    if (play) {
      if (!ws) join();
    } else {
      if (ws) {
        ws.onclose = null;
        ws.close();
        ws = null;
        st = {};
        pic = '';
      }
      drop();
      desk(w);
    }
  }
  addEventListener('hashchange', go);
  $('home').onclick = $('back').onclick = () => {
    location.hash = lib.up(location.hash.slice(1));
  };
  let sayT;
  function tell(t, bad) {
    const s = $('say');
    s.textContent = t;
    s.className = bad ? 'bad' : '';
    s.hidden = false;
    clearTimeout(sayT);
    sayT = setTimeout(() => (s.hidden = true), bad ? 6000 : 3500);
  }
  async function ask(p, o) {
    try {
      const r = await fetch(p, o);
      if (r.status == 401) {
        location.reload();
        return null;
      }
      return await r.json();
    } catch (e) {
      tell('The cab does not answer.', true);
      return null;
    }
  }
  const post = (o) =>
    ask('/set', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(o) });
  function desk(w) {
    const h = $('here');
    h.replaceChildren();
    $('desk').scrollTop = 0;
    $('back').hidden = !w;
    const T = { settings: 'Settings', pictures: 'Burn-in pictures', update: 'Update' },
      own = lib.titles(w);
    $('dn').textContent = T[w] || own || 'ReplayMachine';
    if (own) return lib.open(h, w);
    if (w == 'settings') settings(h);
    else if (w == 'pictures') {
      drops(
        h,
        'pictures',
        '.png,image/png',
        'Choose pictures',
        'PNG only. A screenshot of the game that burned in, at its own size.',
      );
      shots(h);
    } else if (w == 'update')
      drops(
        h,
        'update',
        '.zip',
        'Choose cab-update.zip',
        'The cab installs it by itself when nobody is playing.',
      );
    else
      for (const [k, b, s] of [
        ['play', 'Remote play', 'See and play the cab from here'],
        ['games', 'Games', 'Add some, change names, pictures, logos and sounds'],
        ['categories', 'Categories', 'What is in them, their order and logos'],
        ['settings', 'Settings', 'The same ones as on the cab'],
        ['pictures', 'Burn-in pictures', 'Screenshots for the burn-in fix'],
        ['update', 'Update', 'Install a new version'],
      ]) {
        const c = el('button', 'card' + (k == 'play' ? ' first' : ''));
        c.append(el('b', '', b), el('span', '', s));
        c.onclick = () => {
          if (k == 'play') sound();
          location.hash = k;
        };
        h.append(c);
      }
  }
  // the cab sends the very lists its own settings screens are made of
  async function settings(h) {
    if (!all) h.append(el('p', '', 'One moment…'));
    const q = await ask('/settings');
    if (!q) return;
    if (q.ok) all = q;
    else return h.replaceChildren(el('p', '', q.note));
    if (location.hash == '#settings') lay(h);
  }
  function lay(h) {
    const top = $('desk').scrollTop;
    h.replaceChildren();
    for (const p of all.pages) {
      h.append(el('h2', '', nice(p.n)));
      for (const r of p.rows) {
        const d = el('label', 'set'),
          n = nice(r.n);
        d.append(el('span', '', n));
        const change = async (o) => {
          const q = await post({ page: p.n, row: r.n, ...o });
          if (!q) return;
          tell(q.note ? nice(q.note) : q.ok ? 'Saved' : 'That did not work.', !q.ok);
          if (q.pages) all = q;
          if (location.hash == '#settings') lay(h);
        };
        if (r.k == 'choice' || r.k == 'range') {
          const s = el('select');
          s.setAttribute('aria-label', n);
          if (r.at < 0) s.append(new Option(nice(r.v), -1, true, true));
          r.o.forEach((o, i) => s.append(new Option(nice(o), i, i == r.at, i == r.at)));
          s.onchange = () => change({ at: +s.value });
          d.append(s);
        } else if (r.k == 'text' || r.k == 'secret') {
          const b = el('button', '', r.k == 'secret' ? 'Change' : r.v);
          b.onclick = (e) => {
            e.preventDefault();
            const t = prompt(
              n + (r.k == 'secret' ? ': the new one, at least ' + r.low + ' characters' : ''),
              r.text,
            );
            if (t) change({ text: t });
          };
          d.append(b);
        } else d.append(el('em', '', nice(r.v) + (r.k == 'cab' ? (r.v ? ' · ' : '') + 'on the cab' : '')));
        if (r.tip && !/HTTP/.test(r.tip)) d.append(el('small', '', nice(r.tip)));
        h.append(d);
      }
    }
    h.append(el('h2', '', 'This cab'));
    for (const [w, t] of [
      ['reboot', 'Restart'],
      ['poweroff', 'Turn off'],
    ]) {
      const c = el('button', 'card', t + ' the cab');
      c.onclick = async () => {
        if (confirm(t + ' the cab now?') && (await post({ do: 'power', what: w })))
          tell(w == 'reboot' ? 'Restarting. This page comes back in a minute.' : 'Turning off.');
      };
      h.append(c);
    }
    h.append(el('p', '', 'Version ' + all.version + ', ' + all.free + ' GB free'));
    $('desk').scrollTop = top;
  }
  // ---- files
  const lib = CabLibrary({ el, ask, tell, drops, sound });
  function drops(h, kind, accept, title, text, after) {
    const d = el('label', 'drop'),
      i = el('input'),
      l = el('div');
    i.type = 'file';
    i.accept = accept;
    i.multiple = kind != 'update';
    d.append(el('b', '', title), el('span', '', text), i);
    h.append(d, l);
    const many = async (f) => {
      for (const x of f) await one(x, kind, l);
      if (kind == 'pictures') shots(h);
      if (after) after();
    };
    i.onchange = () => {
      many([...i.files]);
      i.value = '';
    };
    for (const t of ['dragover', 'dragleave', 'drop'])
      d.addEventListener(t, (e) => {
        e.preventDefault();
        d.classList.toggle('over', t == 'dragover');
        if (t == 'drop') many([...e.dataTransfer.files]);
      });
  }
  function one(f, kind, l) {
    return new Promise((done) => {
      const d = el('div', 'up'),
        p = el('progress'),
        m = el('em', '', '0 %'),
        s = el('small');
      p.max = 1;
      p.value = 0;
      d.append(el('span', '', f.name), m, p, s);
      l.prepend(d);
      const x = new XMLHttpRequest();
      const end = (t, bad) => {
        p.remove();
        m.textContent = bad ? 'Not saved' : 'Done';
        s.textContent = t;
        s.className = bad ? 'bad' : '';
        done();
      };
      x.upload.onprogress = (e) => {
        if (e.lengthComputable) {
          p.value = e.loaded / e.total;
          m.textContent = Math.round((100 * e.loaded) / e.total) + ' %';
        }
      };
      x.onload = () => {
        try {
          const q = JSON.parse(x.responseText);
          end(q.note || q.no, !q.ok);
        } catch (e) {
          end('The cab did not understand that.', true);
        }
      };
      x.onerror = () => end('The connection broke.', true);
      x.open('PUT', '/put/' + kind + '/' + encodeURIComponent(f.name));
      x.send(f);
    });
  }
  async function shots(h) {
    const l = await ask('/pictures');
    if (!l || location.hash != '#pictures') return;
    let g = $('shots');
    if (!g) {
      g = el('div');
      g.id = 'shots';
      h.append(g);
    }
    g.replaceChildren(
      ...l.map((n) => {
        const f = el('figure'),
          i = new Image(),
          b = el('button', '', 'Delete');
        i.src = '/picture/' + encodeURIComponent(n);
        i.alt = n;
        i.loading = 'lazy';
        b.onclick = async () => {
          if (confirm('Delete ' + n + '?') && (await post({ do: 'forget', name: n }))) shots(h);
        };
        f.append(i, b);
        return f;
      }),
    );
  }
  // ---- picture and sound
  const out = {
    play(rate, l, r) {
      if (!ac || muted || ac.state != 'running') return;
      const now = ac.currentTime;
      if (this.at < now) this.at = now + 0.045;
      if (this.at > now + 0.2) return;
      const b = ac.createBuffer(2, l.length, rate);
      b.getChannelData(0).set(l);
      b.getChannelData(1).set(r);
      const s = ac.createBufferSource();
      s.buffer = b;
      s.connect(vol);
      s.start(this.at);
      this.at += b.duration;
    },
    at: 0,
  };
  function sound() {
    try {
      if (navigator.audioSession) navigator.audioSession.type = 'playback';
    } catch (e) {}
    if (!ac) {
      ac = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 'interactive' });
      vol = ac.createGain();
      vol.connect(ac.destination);
    }
    if (ac.state != 'running') ac.resume();
    show();
  }
  function newPipe() {
    const c = document.createElement('canvas');
    c.id = 'film';
    c.hidden = true;
    $('film').replaceWith(c);
    const J = JSMpeg,
      ts = new J.Demuxer.TS({}),
      v = new J.Decoder.MPEG1Video({ streaming: true, videoBufferSize: 1 << 20 }),
      a = new J.Decoder.MP2Audio({ streaming: true, audioBufferSize: 1 << 17 });
    let R;
    try {
      R = J.Renderer.WebGL.IsSupported()
        ? new J.Renderer.WebGL({ canvas: c })
        : new J.Renderer.Canvas2D({ canvas: c });
    } catch (e) {
      R = new J.Renderer.Canvas2D({ canvas: c });
    }
    v.connect(R);
    a.connect(out);
    ts.connect(J.Demuxer.TS.STREAM.VIDEO_1, v);
    ts.connect(J.Demuxer.TS.STREAM.AUDIO_1, a);
    pipe = { ts, v, a, c };
    fit();
  }
  function draw() {
    requestAnimationFrame(draw);
    if (!pipe || document.hidden) return;
    let n = 0;
    while (n < 12 && pipe.v.decode()) n++;
    let k = 0;
    while (k++ < 12 && pipe.a.decode());
    if (n) {
      frames++;
      last = performance.now();
      if (pipe.c.hidden) show();
    } else if (!pipe.c.hidden && performance.now() - last > 2500) show();
  }
  function fit() {
    const B = $('box').getBoundingClientRect(),
      t = (st.turn + (+keep('turn-' + (st.tall ? 1 : 0)) || 0)) % 4,
      tall = st.tall,
      asp = st.at == 'game' ? (tall ? 3 / 4 : 4 / 3) : 3 / 4,
      w = Math.min(B.width, B.height * asp),
      h = w / asp,
      c = $('film'),
      odd = t % 2;
    c.style.width = (odd ? h : w) + 'px';
    c.style.height = (odd ? w : h) + 'px';
    c.style.transform = `translate(-50%,-50%) rotate(${-90 * t}deg)`;
    const p = $('pic');
    p.style.width = w + 'px';
    p.style.height = h + 'px';
    p.style.transform = 'translate(-50%,-50%)';
  }
  function show() {
    if ($('app').hidden) return;
    const g = st.at == 'game',
      film = st.may !== 0 && g && pipe && performance.now() - last < 2500,
      p = st.may !== 0 && !g && !!pic;
    $('film').hidden = !film;
    $('pic').hidden = !p;
    document.body.classList.toggle('watch', st.may < 2);
    const m =
      !ws || ws.readyState != 1
        ? 'Connecting to the cab…'
        : st.may === 0
          ? 'Remote play is off. Turn it on at the cab: Settings > Network.'
          : film || p
            ? ''
            : g
              ? 'Waiting for the game’s picture…'
              : st.at == 'attract'
                ? 'Attract mode is playing. Move the stick to stop it.'
                : 'Waiting for the menu’s picture…';
    $('msg').textContent = m;
    $('msg').hidden = !m;
    $('snd').textContent = muted ? 'Sound off' : ac && ac.state == 'running' ? 'Sound on' : 'Tap for sound';
    $('name').textContent = g
      ? st.n
      : { settings: 'Cab settings', attract: 'Attract mode', simple: 'Favorites' }[st.at] || 'Menu';
    $('quit').disabled = !g;
    $('quit').style.opacity = g ? 1 : 0.4;
  }
  // ---- the line to the cab
  function join() {
    if (!want) return;
    ws = new WebSocket('ws://' + location.host + '/ws');
    ws.binaryType = 'arraybuffer';
    ws.onopen = () => {
      tries = 0;
      send();
    };
    ws.onmessage = (e) => {
      if (typeof e.data != 'string') {
        const u = new Uint8Array(e.data);
        if (u[0] == 0x89) {
          const n = URL.createObjectURL(new Blob([u], { type: 'image/png' })),
            o = pic;
          $('pic').onload = () => o && URL.revokeObjectURL(o);
          $('pic').src = pic = n;
          show();
        } else {
          if (!pipe) newPipe();
          pipe.ts.write(e.data);
        }
        return;
      }
      const q = JSON.parse(e.data);
      if ('t' in q) {
        $('ms').textContent = Math.round(performance.now() - q.t) + ' ms';
        return;
      }
      const was = st.r + st.at;
      st = q;
      if (st.r + st.at != was) {
        newPipe();
        if (st.at == 'game') pic = '';
        mark();
      }
      if (q.layout && !fixing) L = q.layout;
      place();
      (q.colors || []).forEach((c, i) => ($('b' + i).style.background = COLOR[c] || c));
      fit();
      show();
    };
    ws.onclose = async () => {
      ws = null;
      show();
      if (++tries > 2) {
        try {
          const q = await (await fetch('/me')).json();
          if (!q.ok) location.reload();
        } catch (e) {}
      }
      setTimeout(join, Math.min(4000, 500 * tries));
    };
  }
  const tx = (o) => {
      if (ws && ws.readyState == 1) ws.send(JSON.stringify(o));
    },
    send = () => tx({ h: [...held], p: me });
  setInterval(() => tx({ t: performance.now(), h: [...held], p: me }), 1000);
  function hold(n, on) {
    if (fixing && on) return;
    if (on == held.has(n)) return;
    on ? held.add(n) : held.delete(n);
    send();
  }
  // ---- controls: thumbs, keyboard, game controller
  document.querySelectorAll('[data-h]').forEach((b) => {
    const n = b.dataset.h;
    b.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      sound();
      try {
        b.setPointerCapture(e.pointerId);
      } catch (x) {}
      b.classList.add('on');
      hold(n, true);
    });
    for (const t of ['pointerup', 'pointercancel', 'lostpointercapture'])
      b.addEventListener(t, () => {
        b.classList.remove('on');
        hold(n, false);
      });
  });
  const S = $('stick'),
    D = ['up', 'down', 'left', 'right'];
  let sp = null;
  function stick(x, y) {
    let w = [];
    const d = Math.hypot(x, y);
    if (d > 0.28) {
      const a = (Math.atan2(y, x) * 4) / Math.PI;
      if (st.at == 'game' && st.ways == 8) {
        const k = (Math.round(a) + 8) % 8;
        w = [
          ['right'],
          ['right', 'down'],
          ['down'],
          ['left', 'down'],
          ['left'],
          ['left', 'up'],
          ['up'],
          ['right', 'up'],
        ][k];
      } else w = [Math.abs(x) > Math.abs(y) ? (x > 0 ? 'right' : 'left') : y > 0 ? 'down' : 'up'];
    }
    const was = D.filter((q) => held.has(q)).join();
    D.forEach((q) => (w.includes(q) ? held.add(q) : held.delete(q)));
    if (D.filter((q) => held.has(q)).join() != was) send();
    const k = Math.min(1, d) / (d || 1);
    $('knob').style.transform = `translate(${x * k * 62}%,${y * k * 62}%)`;
  }
  const mv = (e) => {
    const r = S.getBoundingClientRect();
    stick(((e.clientX - r.left) / r.width) * 2 - 1, ((e.clientY - r.top) / r.height) * 2 - 1);
  };
  S.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    sound();
    sp = e.pointerId;
    try {
      S.setPointerCapture(sp);
    } catch (x) {}
    mv(e);
  });
  S.addEventListener('pointermove', (e) => {
    if (e.pointerId == sp) mv(e);
  });
  for (const t of ['pointerup', 'pointercancel', 'lostpointercapture'])
    S.addEventListener(t, (e) => {
      if (e.pointerId == sp) {
        sp = null;
        stick(0, 0);
      }
    });
  const KEY = {
    ArrowUp: 'up',
    ArrowDown: 'down',
    ArrowLeft: 'left',
    ArrowRight: 'right',
    KeyZ: 'b0',
    KeyX: 'b1',
    KeyA: 'b2',
    KeyC: 'b2',
    Space: 'b0',
    Digit1: 'start',
    Enter: 'start',
    Digit2: 'start2',
    Digit5: 'coin',
    Escape: 'leave',
  };
  for (const t of ['keydown', 'keyup'])
    addEventListener(t, (e) => {
      if (!$('door').hidden || $('app').hidden || e.target.tagName == 'INPUT') return;
      const n = KEY[e.code];
      if (!n || e.metaKey || e.ctrlKey) return;
      if (!$('more').hidden) {
        if (n == 'leave' && t == 'keydown') menu(false);
        return;
      }
      e.preventDefault();
      if (t == 'keydown') sound();
      hold(n, t == 'keydown');
    });
  let gp = '';
  setInterval(() => {
    let g = null;
    try {
      g = [...navigator.getGamepads()].find((q) => q);
    } catch (e) {}
    if (!g) return;
    const b = (i) => g.buttons[i] && g.buttons[i].pressed,
      x = g.axes[0] || 0,
      y = g.axes[1] || 0,
      w = [];
    if (b(12) || y < -0.5) w.push('up');
    if (b(13) || y > 0.5) w.push('down');
    if (b(14) || x < -0.5) w.push('left');
    if (b(15) || x > 0.5) w.push('right');
    if (b(0)) w.push('b0');
    if (b(1)) w.push('b1');
    if (b(2) || b(3)) w.push('b2');
    if (b(9)) w.push('start');
    if (b(8)) w.push('coin');
    const s = w.join();
    if (s != gp) {
      gp.split(',').forEach((q) => q && held.delete(q));
      w.forEach((q) => held.add(q));
      gp = s;
      send();
    }
  }, 8);
  const drop = () => {
    held.clear();
    gp = '';
    document.querySelectorAll('.on').forEach((b) => b.classList.remove('on'));
    $('knob').style.transform = '';
    send();
  };
  addEventListener('blur', drop);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) drop();
    else {
      newPipe();
      if (ac && ac.state != 'running') ac.resume();
    }
  });
  for (const t of ['contextmenu', 'gesturestart', 'dblclick'])
    document.addEventListener(t, (e) => e.preventDefault());
  // ---- where the buttons are, the same for every phone: the cab keeps it
  function place() {
    L.forEach(([x, y, s], i) => {
      const b = $('b' + i).style;
      b.left = x * 100 + '%';
      b.top = y * 100 + '%';
      b.width = s * 100 + '%';
    });
  }
  function fixer(on) {
    drop();
    fixing = on;
    document.body.classList.toggle('fix', on);
    $('fix').hidden = !on;
    if (on) L = L.map((q) => [...q]);
  }
  let dg = null;
  [0, 1, 2].forEach((i) => {
    const b = $('b' + i);
    b.addEventListener('pointerdown', (e) => {
      if (fixing) dg = { i, x: e.clientX, y: e.clientY, l: [...L[i]], far: false };
    });
    b.addEventListener('pointermove', (e) => {
      if (!dg || dg.i != i) return;
      const r = $('btns').getBoundingClientRect(),
        dx = e.clientX - dg.x,
        dy = e.clientY - dg.y;
      if (Math.hypot(dx, dy) > 6) dg.far = true;
      if (dg.far) {
        const c = (v) => Math.round(Math.max(0.1, Math.min(0.9, v)) * 100) / 100;
        L[i][0] = c(dg.l[0] + dx / r.width);
        L[i][1] = c(dg.l[1] + dy / r.height);
        place();
      }
    });
    b.addEventListener('pointerup', () => {
      if (dg && dg.i == i && !dg.far) {
        const z = [0.24, 0.3, 0.36, 0.42];
        L[i][2] = z[(z.findIndex((q) => q >= L[i][2] - 0.02) + 1) % 4];
        place();
      }
      dg = null;
    });
  });
  $('lay').onclick = () => {
    menu(false);
    fixer(true);
  };
  $('was').onclick = () => {
    L = FIRST.map((q) => [...q]);
    place();
  };
  $('ok').onclick = () => {
    fixer(false);
    tx({ do: 'layout', l: L });
  };
  // ---- games
  async function load() {
    try {
      const r = await fetch('/games');
      if (r.ok) {
        games = await r.json();
        list();
      }
    } catch (e) {
      setTimeout(load, 3000);
    }
  }
  function list() {
    const q = $('find').value.trim().toLowerCase().split(/\s+/),
      f = games.filter((g) => q.every((w) => g.n.toLowerCase().includes(w)));
    $('list').replaceChildren(
      ...f.map((g) => {
        const b = document.createElement('button'),
          i = new Image(),
          s = document.createElement('span');
        b.r = g.r;
        i.loading = 'lazy';
        i.alt = '';
        i.src = '/logo/' + encodeURIComponent(g.x) + '.png';
        i.onerror = () => {
          i.remove();
          b.classList.add('bare');
        };
        s.textContent = g.n + (g.both ? ' · 2 players at once' : '');
        b.append(i, s);
        b.onclick = () => {
          sound();
          tx({ do: 'play', r: g.r });
          menu(false);
          $('msg').hidden = false;
          $('msg').textContent = 'Starting ' + g.n + '…';
        };
        return b;
      }),
    );
    if (!f.length) $('list').textContent = games.length ? 'No game with that name.' : 'No games yet.';
    mark();
  }
  function mark() {
    document
      .querySelectorAll('#list button')
      .forEach((b) => b.classList.toggle('now', st.at == 'game' && b.r == st.r));
  }
  function menu(on) {
    drop();
    $('more').hidden = !on;
  }
  function who() {
    $('who').replaceChildren(
      ...[1, 2, 3, 4].map((n) => {
        const b = document.createElement('button');
        b.textContent = n;
        b.setAttribute('aria-label', 'Player ' + n);
        b.setAttribute('aria-pressed', n == me);
        b.onclick = () => {
          drop();
          me = n;
          keep('player', n);
          who();
          send();
        };
        return b;
      }),
    );
  }
  $('open').onclick = () => {
    sound();
    menu(true);
  };
  $('shut').onclick = () => menu(false);
  $('find').oninput = list;
  $('set').onclick = () => {
    tx({ do: 'settings' });
    menu(false);
  };
  $('turn').onclick = () => {
    const k = 'turn-' + (st.tall ? 1 : 0);
    keep(k, ((+keep(k) || 0) + 1) % 4);
    fit();
  };
  $('snd').onclick = () => {
    if (!ac || ac.state != 'running') {
      muted = false;
      sound();
    } else muted = !muted;
    show();
  };
  const ro = new ResizeObserver(fit);
  ro.observe($('box'));
  window.cab = {
    get frames() {
      return frames;
    },
    get st() {
      return st;
    },
  };
  place();
  who();
  door();
  requestAnimationFrame(draw);
}
