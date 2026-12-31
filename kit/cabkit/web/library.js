// Games and categories: everything here ends up in cab-library.json and the folder library on the cab. Every change is saved right away
window.CabLibrary = ({ el, ask, tell, drops, sound }) => {
  let B = null,
    type = null,
    filter = '',
    busy = false;
  const post = async (o, quiet) => {
    const q = await ask('/library', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(o),
    });
    if (!q) return null;
    if (!q.ok) {
      tell(q.note || 'That did not work.', true);
      return null;
    }
    if (!quiet) tell(q.note || 'Saved. The menu follows in a moment.');
    return q;
  };
  const load = async () => {
    const q = await ask('/library');
    if (q && q.games) {
      B = q;
      B.by = Object.fromEntries(q.games.map((g) => [g.x, g]));
      if (!B.types.some((t) => t.t == type)) type = q.show;
    }
    return B;
  };
  const go = (h) => {
      location.hash = h;
    },
    small = (n, s) => (n == 1 ? '1 ' + s : n + ' ' + s + 's'),
    btn = (t, f, c) => {
      const b = el('button', c || '', t);
      b.onclick = (e) => {
        e.preventDefault();
        f(e);
      };
      return b;
    };
  const pic = (kind, id, stamp, alt) => {
    const i = new Image();
    i.alt = alt;
    i.loading = 'lazy';
    if (stamp < 0) {
      const s = el('span', 'nologo', alt);
      return s;
    }
    i.src = '/' + kind + '/' + encodeURIComponent(id) + '.png?' + stamp;
    return i;
  };
  const row = (name, part) => {
    const d = el('div', 'set');
    d.append(el('span', '', name), part);
    return d;
  };
  const choice = (name, opts, now, f) => {
    const s = el('select');
    s.setAttribute('aria-label', name);
    opts.forEach(([v, t]) => s.append(new Option(t, v, v == now, v == now)));
    s.onchange = () => f(s.value);
    return row(name, s);
  };
  const field = (name, val, f, o = {}) => {
    const l = el('label', 'field'),
      i = el('input');
    l.append(el('span', '', name), i);
    i.value = val;
    i.autocomplete = 'off';
    Object.assign(i, o);
    let was = val;
    i.onchange = () => {
      const v = i.value.trim();
      if (v != was) {
        was = v;
        f(v);
      }
    };
    i.onkeydown = (e) => {
      if (e.key == 'Enter') i.blur();
    };
    return l;
  };
  // ---- pick from a long list
  function sheet(title, build) {
    const d = el('div');
    d.id = 'sheet';
    d.setAttribute('role', 'dialog');
    d.setAttribute('aria-label', title);
    const h = el('header'),
      b = el('div', 'body');
    const shut = () => {
        d.remove();
        removeEventListener('hashchange', shut);
        removeEventListener('keydown', esc);
      },
      esc = (e) => {
        if (e.key == 'Escape') shut();
      };
    h.append(
      el('h1', '', title),
      btn('Done', () => {
        shut();
        d.done && d.done();
      }),
    );
    d.append(h, b);
    document.body.append(d);
    addEventListener('hashchange', shut);
    addEventListener('keydown', esc);
    build(b, d, shut);
    h.lastChild.focus();
    return d;
  }
  function several(title, opts, on, done) {
    const set = new Set(on);
    sheet(title, (b, d) => {
      const f = el('input');
      f.type = 'search';
      f.placeholder = 'Find';
      f.setAttribute('aria-label', 'Find');
      if (opts.length > 12) b.append(f);
      const l = el('div', 'ticks');
      b.append(l);
      const items = opts.map(([v, t, s]) => {
        const w = el('label', 'tick'),
          c = el('input');
        c.type = 'checkbox';
        c.checked = set.has(v);
        c.onchange = () => (c.checked ? set.add(v) : set.delete(v));
        const x = el('span', '', t);
        if (s) x.append(el('small', '', s));
        w.append(c, x);
        w.key = (t + ' ' + (s || '')).toLowerCase();
        return w;
      });
      items.sort((a, z) => z.firstChild.checked - a.firstChild.checked);
      l.append(...items);
      f.oninput = () => {
        const q = f.value.toLowerCase();
        items.forEach((i) => (i.hidden = !i.key.includes(q)));
      };
      d.done = () => done([...set]);
    });
  }
  // ---- drag to order. The handle also takes the arrow keys
  function order(box, done) {
    const items = () => [...box.children],
      ids = () => items().map((i) => i.dataset.id);
    for (const it of items()) {
      const h = el('button', 'grip');
      h.setAttribute('aria-label', 'Move ' + (it.dataset.name || ''));
      h.append(el('i'), el('i'), el('i'));
      it.append(h);
      h.onclick = (e) => {
        e.preventDefault();
        e.stopPropagation();
      };
      h.onkeydown = (e) => {
        const up = e.key == 'ArrowUp',
          o = up ? it.previousElementSibling : it.nextElementSibling;
        if ((up || e.key == 'ArrowDown') && o) {
          e.preventDefault();
          up ? o.before(it) : o.after(it);
          h.focus();
          done(ids());
        }
      };
      h.onpointerdown = (e) => {
        e.preventDefault();
        h.setPointerCapture(e.pointerId);
        const was = ids().join(),
          desk = document.getElementById('desk');
        let y = e.clientY,
          at = y - it.getBoundingClientRect().top,
          live = true;
        it.classList.add('moving');
        const place = () => {
          it.style.transform = '';
          const top = it.getBoundingClientRect().top;
          const o = items().find(
            (q) => q != it && ((r) => y > r.top && y < r.bottom)(q.getBoundingClientRect()),
          );
          if (o) {
            const r = o.getBoundingClientRect(),
              after = it.compareDocumentPosition(o) & 4;
            if (after ? y > r.top + r.height / 2 : y < r.top + r.height / 2)
              after ? o.after(it) : o.before(it);
          }
          it.style.transform = `translateY(${y - at - it.getBoundingClientRect().top}px)`;
        };
        const roll = () => {
          if (!live) return;
          const e = 70,
            s = y < e ? -(e - y) / 5 : y > innerHeight - e ? (y - innerHeight + e) / 5 : 0;
          if (s) {
            desk.scrollTop += s;
            place();
          }
          requestAnimationFrame(roll);
        };
        roll();
        h.onpointermove = (e) => {
          y = e.clientY;
          place();
        };
        h.onpointerup = h.onpointercancel = () => {
          live = false;
          h.onpointermove = h.onpointerup = h.onpointercancel = null;
          it.style.transform = '';
          it.classList.remove('moving');
          if (ids().join() != was) done(ids());
        };
      };
    }
  }
  // ---- pictures are made to size here, so the cab only has to keep them
  const canvas = (w, h) => {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    const x = c.getContext('2d', { willReadFrequently: true });
    x.imageSmoothingQuality = 'high';
    return x;
  };
  const b64 = (u) => {
    let s = '';
    for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode(...u.subarray(i, i + 8192));
    return btoa(s);
  };
  function image(src) {
    return new Promise((yes, no) => {
      const i = new Image();
      i.onload = () => yes(i);
      i.onerror = () => no(new Error('picture'));
      i.src = src instanceof Blob ? URL.createObjectURL(src) : src;
    });
  }
  function shrink(img, sx, sy, sw, sh, w, h) {
    let c = canvas(Math.max(1, Math.round(sw)), Math.max(1, Math.round(sh)));
    c.drawImage(img, sx, sy, sw, sh, 0, 0, c.canvas.width, c.canvas.height);
    while (c.canvas.width > 2 * w && c.canvas.height > 2 * h) {
      const n = canvas(c.canvas.width >> 1, c.canvas.height >> 1);
      n.drawImage(c.canvas, 0, 0, n.canvas.width, n.canvas.height);
      c = n;
    }
    return c.canvas;
  }
  function trim(img) {
    const k = Math.min(1, 1200 / Math.max(img.width, img.height)),
      w = Math.max(1, Math.round(img.width * k)),
      h = Math.max(1, Math.round(img.height * k)),
      c = canvas(w, h);
    c.drawImage(img, 0, 0, w, h);
    const d = c.getImageData(0, 0, w, h).data;
    let l = w,
      r = -1,
      t = h,
      b = -1;
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++)
        if (d[(y * w + x) * 4 + 3] > 40) {
          l = Math.min(l, x);
          r = Math.max(r, x);
          t = Math.min(t, y);
          b = y;
        }
    return r < 0 ? null : { c: c.canvas, l, t, w: r - l + 1, h: b - t + 1 };
  }
  function colors(ctx) {
    const { width: w, height: h } = ctx.canvas,
      d = ctx.getImageData(0, 0, w, h).data,
      px = new Uint8Array(w * h),
      list = [],
      BG = [27, 15, 30];
    for (let i = 0; i < w * h; i++) {
      const a = d[i * 4 + 3];
      if (a <= 40) continue;
      list.push([0, 1, 2].map((k) => Math.round((d[i * 4 + k] * a + BG[k] * (255 - a)) / 255)).concat(i));
    }
    let boxes = [list];
    while (boxes.length < 255) {
      let best = -1,
        ax = 0,
        most = 0;
      boxes.forEach((b, i) => {
        if (b.length < 2) return;
        for (let k = 0; k < 3; k++) {
          let lo = 255,
            hi = 0;
          for (const p of b) {
            if (p[k] < lo) lo = p[k];
            if (p[k] > hi) hi = p[k];
          }
          const v = (hi - lo) * Math.sqrt(b.length);
          if (hi > lo && v > most) {
            most = v;
            best = i;
            ax = k;
          }
        }
      });
      if (best < 0) break;
      const b = boxes[best].sort((p, q) => p[ax] - q[ax]);
      let m = b.length >> 1;
      while (m < b.length - 1 && b[m][ax] == b[m - 1][ax]) m++;
      if (b[m][ax] == b[m - 1][ax]) {
        m = b.length >> 1;
        while (m > 1 && b[m][ax] == b[m - 1][ax]) m--;
      }
      boxes.splice(best, 1, b.slice(0, m), b.slice(m));
    }
    const pal = [0, 0, 0],
      alpha = [0];
    boxes = boxes.filter((b) => b.length);
    boxes.forEach((b, i) => {
      for (let k = 0; k < 3; k++) pal.push(Math.round(b.reduce((s, p) => s + p[k], 0) / b.length));
      alpha.push(255);
      for (const p of b) px[p[3]] = i + 1;
    });
    return { pal: b64(Uint8Array.from(pal)), alpha: b64(Uint8Array.from(alpha)), px: b64(px) };
  }
  const solid = (ctx) => {
    const d = ctx.getImageData(0, 0, ctx.canvas.width, ctx.canvas.height).data,
      o = new Uint8Array((d.length / 4) * 3);
    for (let i = 0; i < d.length / 4; i++) for (let k = 0; k < 3; k++) o[i * 3 + k] = d[i * 4 + k];
    return b64(o);
  };
  async function shot(x, src) {
    const i = await image(src),
      s = Math.min(i.width, i.height),
      l = (i.width - s) / 2,
      t = (i.height - s) / 2,
      a = canvas(120, 120),
      c = canvas(36, 72);
    a.drawImage(shrink(i, l, t, s, s, 120, 120), 0, 0, 120, 120);
    c.drawImage(shrink(i, l, t, s, s, 36, 72), 0, 0, 36, 72);
    return post({ do: 'picture', kind: 'shot', x, ...colors(a), raw: solid(c) }, true);
  }
  const fitted = (q, w, h, m, tall) => {
    const c = canvas(w, h),
      k = Math.min((w - 2 * m) / q.w, (h / tall - 2 * m) / q.h),
      W = q.w * k,
      H = q.h * k * tall;
    c.drawImage(shrink(q.c, q.l, q.t, q.w, q.h, W, H), (w - W) / 2, (h - H) / 2, W, H);
    return c;
  };
  async function lettering(where, src) {
    const q = trim(src instanceof HTMLCanvasElement ? src : await image(src));
    if (!q) {
      tell('That picture is empty.', true);
      return null;
    }
    const a = fitted(q, 144, 54, 2, 1);
    if (where.x) {
      const c = fitted(q, 54, 24, 0, 2),
        d = canvas(54, 24);
      d.fillStyle = 'rgb(27,15,30)';
      d.fillRect(0, 0, 54, 24);
      d.drawImage(c.canvas, 0, 0);
      return post({ do: 'picture', kind: 'tile', x: where.x, ...colors(a), raw: solid(d) }, true);
    }
    return post({ do: 'picture', kind: 'cat', ...where, ...colors(a) }, true);
  }
  const INKS = [
    ['#fff4d8', '#ffc531', '#ff7a1c', '#4a1200'],
    ['#e8fff8', '#58f0c0', '#18a8a0', '#02282c'],
    ['#ffe6f4', '#ff7ab8', '#d8307a', '#3c0424'],
    ['#eaf4ff', '#8cc4ff', '#4a7cf0', '#08143c'],
    ['#f4ffe0', '#b8ec50', '#58a828', '#12300a'],
    ['#fff0ec', '#ff8a6a', '#e03c3c', '#3c0606'],
    ['#f4ecff', '#c4a0ff', '#8450e0', '#1c0840'],
  ];
  async function written(name) {
    await document.fonts.load('40px Cab');
    const w = name.toUpperCase().split(' '),
      W = 576,
      H = 216,
      c = canvas(W, H);
    let l = [w.join(' ')];
    if (w.length > 1 && l[0].length > 7) {
      let k = 1,
        b = 1e9;
      for (let i = 1; i < w.length; i++) {
        const m = Math.max(w.slice(0, i).join(' ').length, w.slice(i).join(' ').length);
        if (m < b) {
          b = m;
          k = i;
        }
      }
      l = [w.slice(0, k).join(' '), w.slice(k).join(' ')];
    }
    const p = INKS[[...name].reduce((s, q) => (s * 31 + q.charCodeAt(0)) >>> 0, 7) % INKS.length],
      room = (H - 24) / l.length;
    c.textAlign = 'center';
    c.textBaseline = 'middle';
    c.lineJoin = 'round';
    l.forEach((t, i) => {
      let z = room * 0.8;
      c.font = z + 'px Cab';
      const k = Math.min(1, (W - 40) / c.measureText(t).width);
      z *= k;
      c.font = z + 'px Cab';
      const y = 12 + room * (i + 0.5),
        g = c.createLinearGradient(0, y - z / 2, 0, y + z / 2);
      g.addColorStop(0, p[0]);
      g.addColorStop(0.5, p[1]);
      g.addColorStop(1, p[2]);
      c.strokeStyle = p[3];
      c.lineWidth = 20;
      c.strokeText(t, W / 2, y);
      c.fillStyle = g;
      c.fillText(t, W / 2, y);
    });
    return c.canvas;
  }
  const file = (accept, f) => {
    const i = el('input');
    i.type = 'file';
    i.accept = accept;
    i.style.display = 'none';
    i.onchange = async () => {
      if (i.files[0])
        try {
          await f(i.files[0]);
        } catch (e) {
          tell('This phone can not read that picture.', true);
        }
      i.remove();
    };
    document.body.append(i);
    i.click();
  };
  // whatever has no picture yet gets one: lettering from its name, and for a game the picture other emulators use
  async function missing() {
    if (busy || !B) return;
    busy = true;
    let n = 0;
    const done = new Set(JSON.parse(sessionStorage.getItem('tried') || '[]'));
    try {
      for (const t of B.types)
        for (const c of t.cats)
          if (c.logo < 0) {
            await lettering({ t: t.t, c: c.id }, await written(c.n));
            n++;
          }
      for (const g of B.games)
        if (g.new && !done.has(g.x)) {
          if (g.tile < 0) {
            await lettering({ x: g.x }, await written(g.n));
            n++;
          }
          if (g.shot < 0) {
            done.add(g.x);
            const q = await ask('/library', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ do: 'find', words: g.n }),
              }),
              f = q && q.ok && q.l.find((r) => r.n.toLowerCase() == g.n.toLowerCase() && r.kind == 'GAME');
            if (f) {
              await shot(g.x, '/found/' + f.id);
              n++;
            }
          }
        }
    } catch (e) {}
    sessionStorage.setItem('tried', JSON.stringify([...done]));
    busy = false;
    if (n) {
      await load();
      again();
    }
  }
  let page = null;
  const again = () => {
    const h = document.getElementById('here'),
      top = document.getElementById('desk').scrollTop;
    if (page && page.at == location.hash && !document.getElementById('sheet')) {
      h.replaceChildren();
      page.f(h);
      document.getElementById('desk').scrollTop = top;
    }
  };
  const change = async (o, q) => {
    const r = await post(o, q);
    await load();
    again();
    return r;
  };
  // ---- categories
  function categories(h) {
    const T = B.types.find((t) => t.t == type) || B.types[0],
      all = [];
    for (const c of B.top) if (c.id != 'other') all.push(['top.' + c.id, c.n]);
    for (const t of B.types)
      if (t.t == type || B.shelf.some((s) => s.startsWith(t.t + '.')))
        for (const c of t.cats) if (c.g.length && !c.hide) all.push([t.t + '.' + c.id, c.n]);
    h.append(
      el('h2', '', 'Always on top'),
      el('p', 'dim', 'These three stay in place while the rest scrolls.'),
    );
    B.shelf.forEach((s, i) =>
      h.append(
        choice(['Left', 'Middle', 'Right'][i], all, s, (v) => {
          const l = [...B.shelf],
            k = l.indexOf(v);
          if (k >= 0) l[k] = l[i];
          l[i] = v;
          change({ do: 'shelf', l });
        }),
      ),
    );
    h.append(el('h2', '', 'Categories'));
    const chips = el('div', 'chips');
    for (const t of B.types) {
      const b = btn(
        t.t == 'mine' ? 'The cab’s own' : nice(t.n),
        () => {
          type = t.t;
          again();
        },
        t.t == type ? 'on' : '',
      );
      b.setAttribute('aria-pressed', t.t == type);
      chips.append(b);
    }
    chips.append(
      btn(
        '+ New set',
        async () => {
          const n = prompt('A name for the new set, like “Kids”');
          if (n && n.trim()) {
            const r = await post({ do: 'newtype', name: n }, true);
            if (r) {
              await load();
              type = r.id;
              again();
            }
          }
        },
        'dash',
      ),
    );
    h.append(chips);
    if (T.t == B.show) h.append(el('p', 'dim', 'The menu shows this set.'));
    else
      h.append(
        el('p', 'dim', 'The menu shows “' + showName() + '” right now.'),
        btn('Show this set in the menu', () => change({ do: 'view', show: T.t }), 'wide'),
      );
    const l = el('div', 'list');
    for (const c of T.cats) {
      const a = el('a', 'item' + (c.hide || !c.g.length ? ' off' : ''));
      a.href = '#cat/' + T.t + '/' + c.id;
      a.dataset.id = c.id;
      a.dataset.name = c.n;
      const x = el('span', 'who');
      x.append(el('b', '', c.n), el('small', '', c.hide ? 'Hidden' : small(c.g.length, 'game')));
      a.append(pic('cat', T.t + '.' + c.id, c.logo, c.n), x);
      l.append(a);
    }
    h.append(l);
    order(l, (ids) => {
      T.cats.sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id));
      post({ do: 'order', t: T.t, l: ids });
    });
    h.append(
      btn(
        'Add a category',
        async () => {
          const n = prompt('A name for the new category');
          if (!n || !n.trim()) return;
          const r = await post({ do: 'newcat', t: T.t, name: n }, true);
          if (!r) return;
          await lettering({ t: T.t, c: r.id }, await written(n.trim()));
          await load();
          go('cat/' + T.t + '/' + r.id);
        },
        'yes',
      ),
    );
    if (T.own)
      h.append(
        btn(
          'Delete this set',
          async () => {
            if (confirm('Delete the set “' + nice(T.n) + '” and its categories? The games stay.')) {
              await post({ do: 'reset', t: T.t }, true);
              type = null;
              await load();
              again();
            }
          },
          'wide',
        ),
      );
    h.append(el('h2', '', 'Always there'));
    const m = el('div', 'list');
    for (const c of B.top) {
      const a = el('a', 'item' + (c.hide ? ' off' : ''));
      a.href = '#cat/top/' + c.id;
      const x = el('span', 'who');
      x.append(el('b', '', c.n), el('small', '', c.hide ? 'Hidden' : small(c.g.length, 'game')));
      a.append(pic('cat', 'top.' + c.id, c.logo, c.n), x);
      m.append(a);
    }
    h.append(m);
  }
  const showName = () => {
      const n = (B.shows.find((s) => s[0] == B.show) || ['', 'Category'])[1];
      return B.show == 'mine' ? 'The cab’s own' : nice(n);
    },
    nice = (t) => t.charAt(0).toUpperCase() + t.slice(1).toLowerCase();
  function category(h, t, id) {
    const top = t == 'top',
      c = (top ? B.top : (B.types.find((q) => q.t == t) || { cats: [] }).cats).find((q) => q.id == id);
    if (!c) {
      h.append(el('p', '', 'This category is gone.'));
      return;
    }
    const set = (n, q) => change({ do: 'cat', t, c: id, new: n }, q),
      where = { t, c: id };
    const big = el('div', 'logo');
    big.append(pic('cat', t + '.' + id, c.logo, c.n));
    h.append(big);
    const b = el('div', 'chips mid');
    b.append(
      btn('Upload a logo', () =>
        file('image/*', async (f) => {
          if (await lettering(where, f)) {
            await load();
            again();
            tell('Logo saved');
          }
        }),
      ),
      btn('Make one from the name', async () => {
        if (await lettering(where, await written(c.n))) {
          await load();
          again();
          tell('Logo saved');
        }
      }),
    );
    if (c.logo > 0 && !c.own) b.append(btn('Original logo', () => change({ do: 'nologo', ...where })));
    h.append(b);
    h.append(field('Name', c.n, (v) => set({ name: v }), { maxLength: 40 }));
    if (!top) {
      h.append(el('h2', '', 'Games join by themselves if'));
      const r = c.rule || {},
        any = !Object.keys(r).length,
        put = (k, v) => {
          const n = { ...r };
          if (v && v.length) n[k] = v;
          else delete n[k];
          set({ rule: n });
        };
      const show = (k, map) => (r[k] ? r[k].map((v) => (map ? map[v] || v : v)).join(', ') : 'Any');
      if (c.rule === null) h.append(el('p', 'dim', 'They fit in no other category of this set.'));
      else {
        const kinds = Object.fromEntries(B.kinds),
          tops = [...new Set(B.games.map((g) => g.gn.split(' / ')[0]).filter(Boolean))].sort(),
          genres = [
            ...tops.map((v) => [v, v, 'all of it']),
            ...[...new Set(B.games.map((g) => g.gn).filter((v) => v.includes(' / ')))]
              .sort()
              .map((v) => [v, v]),
          ],
          count = (k) => {
            const m = {};
            B.games.forEach((g) => k(g).forEach((v) => (m[v] = (m[v] || 0) + 1)));
            return m;
          },
          mk = count((g) => g.mm);
        const line = (name, k, opts, map) =>
          h.append(
            row(
              name,
              btn(show(k, map), () => several(name, opts, r[k] || [], (v) => put(k, v)), 'val'),
            ),
          );
        line('The cab’s own category is', 'kind', B.kinds, kinds);
        line('Standard genre is', 'genre', genres);
        line(
          'Publisher is',
          'maker',
          Object.keys(mk)
            .sort((a, b) => (a.toLowerCase() < b.toLowerCase() ? -1 : 1))
            .map((v) => [v, v, small(mk[v], 'game')]),
        );
        const y = el('span', 'years'),
          yi = (i, l) => {
            const q = el('input');
            q.inputMode = 'numeric';
            q.maxLength = 4;
            q.placeholder = 'Any';
            q.setAttribute('aria-label', l);
            q.value = r.year ? r.year[i] : '';
            q.onchange = () => {
              const a = +from.value || 0,
                z = +to.value || 0;
              if (!a && !z) put('year', null);
              else if ((!a || (a > 1969 && a < 2100)) && (!z || (z > 1969 && z < 2100)))
                put('year', [a || z, z || a]);
              else tell('A year like 1985, please.', true);
            };
            return q;
          },
          from = yi(0, 'From year'),
          to = yi(1, 'To year');
        y.append(from, ' to ', to);
        h.append(row('Year', y));
        line('Players', 'players', [
          [1, '1'],
          [2, '2'],
          [3, '3'],
          [4, '4'],
        ]);
        line(
          'Screen',
          'way',
          [
            ['tall', 'Tall'],
            ['wide', 'Wide'],
          ],
          { tall: 'Tall', wide: 'Wide' },
        );
        h.append(
          el(
            'p',
            'dim',
            any
              ? 'Pick at least one, or add games by hand.'
              : 'All of these have to fit. ' + small(c.g.length, 'game') + ' now, and new ones join too.',
          ),
        );
      }
      h.append(el('h2', '', 'By hand'));
      const m = el('div', 'chips');
      for (const [l, s, w] of [
        [c.add, '+ ', 0],
        [c.drop, '− ', 1],
      ])
        for (const x of l) {
          const n = btn(
            s + (B.by[x] ? B.by[x].n : x),
            () => set(w ? { drop: c.drop.filter((q) => q != x) } : { add: c.add.filter((q) => q != x) }),
            w ? '' : 'on',
          );
          n.title = 'Undo';
          m.append(n);
        }
      m.append(
        btn(
          'Pick games',
          () =>
            several(
              c.n,
              B.games.map((g) => [g.x, g.n, String(g.y)]),
              c.g,
              async (v) => {
                const was = new Set(c.g),
                  now = new Set(v),
                  inn = v.filter((x) => !was.has(x)),
                  out = c.g.filter((x) => !now.has(x));
                if (!inn.length && !out.length) return;
                set({
                  add: [...c.add.filter((x) => !out.includes(x)), ...inn.filter((x) => !c.drop.includes(x))],
                  drop: [...c.drop.filter((x) => !inn.includes(x)), ...out.filter((x) => !c.add.includes(x))],
                });
              },
            ),
          'dash',
        ),
      );
      h.append(m);
    }
    h.append(el('h2', '', 'In the menu'));
    if (id != 'other')
      h.append(
        choice(
          'Order of its games',
          [
            ['', 'Like the menu'],
            ['pop', 'Popularity'],
            ['az', 'Name'],
            ['year', 'Year'],
            ...(top ? [] : [['own', 'My own order']]),
          ],
          c.sort,
          (v) => set(v == 'own' ? { sort: v, order: c.g } : { sort: v }),
        ),
      );
    h.append(
      choice(
        'Shown',
        [
          ['1', 'Yes'],
          ['', 'No'],
        ],
        c.hide ? '' : '1',
        (v) => set({ hide: !v }),
      ),
    );
    if (c.sort == 'own') {
      h.append(el('p', 'dim', 'Drag the games into place.'));
      const l = el('div', 'list slim');
      for (const x of c.g) {
        const a = el('div', 'item');
        a.dataset.id = x;
        const g = B.by[x];
        a.dataset.name = g.n;
        a.append(pic('tile', x, g.tile, g.n), el('span', 'who', g.n));
        l.append(a);
      }
      h.append(l);
      order(l, (ids) => {
        c.g = ids;
        post({ do: 'cat', t, c: id, new: { order: ids } });
      });
    }
    if (c.own)
      h.append(
        btn(
          'Delete this category',
          async () => {
            if (confirm('Delete “' + c.n + '”? The games stay.')) {
              await post({ do: 'reset', ...where }, true);
              await load();
              history.back();
            }
          },
          'wide',
        ),
      );
    else if (c.ch)
      h.append(
        btn(
          'Back to how it came',
          async () => {
            if (confirm('Undo all your changes to “' + c.n + '”?')) change({ do: 'reset', ...where });
          },
          'wide',
        ),
      );
  }
  // ---- games
  function games(h) {
    drops(
      h,
      'games',
      '.zip',
      'Add games',
      'One .zip for each game, as the emulator needs them.',
      async () => {
        await load();
        if (location.hash == '#games') {
          list();
          missing();
        }
      },
    );
    const f = el('input');
    f.type = 'search';
    f.placeholder = 'Find a game';
    f.setAttribute('aria-label', 'Find a game');
    f.value = filter;
    f.className = 'find';
    const l = el('div', 'list slim');
    h.append(f, l);
    const list = () => {
      const q = filter.toLowerCase(),
        r = B.games.filter((g) => g.n.toLowerCase().includes(q) || g.x.includes(q));
      l.replaceChildren(
        ...r.slice(0, 60).map((g) => {
          const a = el('a', 'item' + (g.hide ? ' off' : ''));
          a.href = '#game/' + g.x;
          const x = el('span', 'who');
          x.append(
            el('b', '', g.n),
            el(
              'small',
              '',
              [g.y, g.m.replace(/[[\]]/g, ''), g.hide ? 'hidden' : g.ch ? 'changed' : '']
                .filter(Boolean)
                .join(' · '),
            ),
          );
          a.append(pic('tile', g.x, g.tile, g.n), x);
          return a;
        }),
      );
      if (r.length > 60)
        l.append(
          btn(
            'Show all ' + r.length,
            () => {
              l.replaceChildren(
                ...r.map((g) => {
                  const a = el('a', 'item');
                  a.href = '#game/' + g.x;
                  a.append(pic('tile', g.x, g.tile, g.n), el('span', 'who', g.n));
                  return a;
                }),
              );
            },
            'wide',
          ),
        );
      if (!r.length) l.append(el('p', 'dim', 'No game with that name.'));
    };
    f.oninput = () => {
      filter = f.value;
      list();
    };
    list();
    if (B.rest.length) {
      h.append(el('h2', '', 'On the card, not in the menu'));
      const m = el('div', 'list slim');
      for (const g of B.rest) {
        const d = el('div', 'item'),
          x = el('span', 'who');
        x.append(
          el('b', '', g.n),
          el(
            'small',
            '',
            g.of
              ? 'Belongs to ' + g.of
              : [g.y, g.m, g.c ? 'made for a ' + g.c : ''].filter(Boolean).join(' · '),
          ),
        );
        d.append(
          x,
          btn('Add', async () => {
            await post({ do: 'game', x: g.x, new: { show: 1 } });
            await load();
            again();
            missing();
          }),
        );
        m.append(d);
      }
      h.append(m);
    }
  }
  function game(h, x) {
    const g = B.by[x];
    if (!g) {
      h.append(el('p', '', 'This game is gone.'));
      return;
    }
    const set = (n) => change({ do: 'game', x, new: n });
    const face = el('div', 'face'),
      s = el('div', 'shot'),
      b = el('div', 'acts');
    s.append(pic('shot', x, g.shot, 'Picture of ' + g.n), pic('tile', x, g.tile, g.n));
    b.append(
      btn('Upload a picture', () =>
        file('image/*', async (f) => {
          if (await shot(x, f)) {
            await load();
            again();
            tell('Picture saved');
          }
        }),
      ),
      btn('Find a picture', () => finder(x, g)),
      btn('Upload a logo', () =>
        file('image/*', async (f) => {
          if (await lettering({ x }, f)) {
            await load();
            again();
            tell('Logo saved');
          }
        }),
      ),
      btn('Logo from the name', async () => {
        if (await lettering({ x }, await written(g.n))) {
          await load();
          again();
          tell('Logo saved');
        }
      }),
    );
    if (g.shot > 0 && !g.new)
      b.append(btn('Original picture', () => change({ do: 'nopicture', kind: 'shot', x })));
    if (g.tile > 0 && !g.new)
      b.append(btn('Original logo', () => change({ do: 'nopicture', kind: 'tile', x })));
    face.append(s, b);
    h.append(face);
    h.append(
      el('h2', '', 'Details'),
      field('Title', g.n, (v) => set({ n: v }), { maxLength: 48 }),
      field(
        'Year',
        String(g.y),
        (v) => {
          if (!v || (/^(19[7-9]|20)\d+$/.test(v) && v.length == 4)) set({ y: +v || null });
          else tell('A year like 1985, please.', true);
        },
        { inputMode: 'numeric', maxLength: 4 },
      ),
      field('Publisher', g.m, (v) => set({ m: v }), { maxLength: 24 }),
    );
    const gl = field('Standard genre', g.gn, (v) => set({ gn: v }), { maxLength: 60 }),
      dl = el('datalist');
    dl.id = 'genres';
    [...new Set(B.games.map((q) => q.gn))].sort().forEach((v) => {
      const o = el('option');
      o.value = v;
      dl.append(o);
    });
    gl.append(dl);
    gl.querySelector('input').setAttribute('list', 'genres');
    h.append(gl);
    for (const t of B.types)
      if (t.t == 'mine' || t.own) {
        h.append(el('h2', '', t.t == 'mine' ? 'Categories' : nice(t.n)));
        const m = el('div', 'chips');
        for (const c of t.cats) {
          const on = c.g.includes(x),
            q = btn(c.n, () => change({ do: 'member', t: t.t, c: c.id, x, on: !on }), on ? 'on' : '');
          q.setAttribute('aria-pressed', on);
          m.append(q);
        }
        h.append(m);
      }
    h.append(el('h2', '', 'Sound in the menu'));
    const mu = el('div', 'chips');
    mu.append(
      btn(g.mus ? 'Replace the sound' : 'Upload a sound', () =>
        file('audio/*,.mp3,.m4a,.ogg,.wav', (f) => {
          const e = (f.name.match(/\.\w+$/) || ['.mp3'])[0].toLowerCase();
          return new Promise((ok) => {
            tell('Sending…');
            const r = new XMLHttpRequest();
            r.onload = async () => {
              let q = {};
              try {
                q = JSON.parse(r.responseText);
              } catch (z) {}
              tell(q.note || q.no || 'That did not work.', !q.ok);
              if (q.ok) {
                await load();
                again();
              }
              ok();
            };
            r.onerror = () => {
              tell('The connection broke.', true);
              ok();
            };
            r.open('PUT', '/put/music/' + x + e);
            r.send(f);
          });
        }),
      ),
    );
    if (g.mus) mu.append(btn('Original sound', () => change({ do: 'nomusic', x })));
    h.append(mu);
    if (!B.sound)
      h.append(el('p', 'dim', 'Game sounds are off right now. Turn them on in Settings, under Sound.'));
    h.append(el('h2', '', 'How it plays'));
    const k = el('div');
    k.append(el('p', 'dim', 'One moment…'));
    h.append(k);
    const lay = (q) => {
      k.replaceChildren();
      if (!q || !q.rows || !q.rows.length) {
        k.append(el('p', 'dim', 'Nothing to set for this game.'));
        return;
      }
      for (const r of q.rows)
        k.append(
          choice(
            nice(r.n),
            r.o.map((o, i) => [String(i), nice(o)]),
            String(r.at),
            async (v) => {
              const n = await post({ do: 'setup', x, row: r.i, at: +v });
              if (n) lay(n);
            },
          ),
        );
      if (!q.plain)
        k.append(
          btn(
            'Back to the standard',
            async () => {
              const n = await post({ do: 'standard', x });
              if (n) lay(n);
            },
            'wide',
          ),
        );
    };
    ask('/setup/' + x).then((q) => {
      if (k.isConnected) lay(q);
    });
    h.append(
      el('h2', '', 'In the menu'),
      choice(
        'Shown',
        [
          ['1', 'Yes'],
          ['', 'No'],
        ],
        g.hide ? '' : '1',
        (v) => set({ hide: !v }),
      ),
    );
    if (g.new)
      h.append(
        btn(
          'Take it out of the menu',
          async () => {
            await post({ do: 'game', x, new: { show: 0 } });
            await load();
            history.back();
          },
          'wide',
        ),
      );
    if (g.ch && !g.new)
      h.append(
        btn(
          'Back to how it came',
          () => {
            if (confirm('Undo your changes to ' + g.n + ', with its pictures and sound?'))
              change({ do: 'reset', x });
          },
          'wide',
        ),
      );
  }
  function finder(x, g) {
    sheet('Pictures of ' + g.n, async (b, d, shut) => {
      const f = el('input'),
        l = el('div', 'finds');
      f.type = 'search';
      f.value = g.n;
      f.setAttribute('aria-label', 'Game to look for');
      b.append(f, l);
      const look = async () => {
        l.replaceChildren(el('p', 'dim', 'Looking…'));
        const q = await ask('/library', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ do: 'find', words: f.value }),
        });
        l.replaceChildren();
        if (!q || !q.ok) {
          l.append(el('p', 'dim', (q && q.note) || 'That did not work.'));
          return;
        }
        if (!q.l.length) l.append(el('p', 'dim', 'Nothing found. Try fewer words.'));
        for (const r of q.l) {
          const c = btn('', async () => {
              try {
                if (await shot(x, '/found/' + r.id)) {
                  shut();
                  await load();
                  again();
                  tell('Picture saved');
                }
              } catch (e) {
                tell('That picture did not arrive.', true);
              }
            }),
            i = new Image();
          i.src = '/found/' + r.id;
          i.alt = r.n + ', ' + (r.kind == 'GAME' ? 'in the game' : 'title');
          i.loading = 'lazy';
          c.append(i, el('small', '', r.n));
          l.append(c);
        }
      };
      f.onchange = look;
      await look();
    });
  }
  return {
    titles: (w) =>
      w == 'categories'
        ? 'Categories'
        : w == 'games'
          ? 'Games'
          : w.startsWith('cat/')
            ? 'Category'
            : w.startsWith('game/')
              ? ((B && B.by[w.slice(5)]) || { n: 'Game' }).n
              : null,
    async open(h, w) {
      const at = location.hash;
      if (!B) h.append(el('p', '', 'One moment…'));
      await load();
      if (!B || location.hash != at) return;
      const p = w.split('/');
      page = {
        at,
        f: (q) =>
          w == 'categories'
            ? categories(q)
            : w == 'games'
              ? games(q)
              : p[0] == 'cat'
                ? category(q, p[1], p[2])
                : game(q, p[1]),
      };
      h.replaceChildren();
      page.f(h);
      if (p[0] == 'game') document.getElementById('dn').textContent = B.by[p[1]] ? B.by[p[1]].n : 'Game';
      missing();
    },
    up: (w) => (w.startsWith('cat/') ? 'categories' : w.startsWith('game/') ? 'games' : ''),
  };
};
