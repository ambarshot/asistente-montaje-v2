// Vista Preparar (Fase 4): elegir los pasos, seguir su progreso paso a paso y ver el resultado.
// La lista de pasos es la misma antes, durante y después: cada fila dice cómo va su paso.
"use strict";

(function () {
  const { t } = window.i18n;
  const { $, api, anunciar, mostrarAviso, ocultarAviso, formatoNumero } = window.comun;
  const PAUSA_SONDEO = 400;
  const FALLOS_MAXIMOS = 5;
  const ESTADOS = { listo: t("web.preparar.encendido"), apagado: t("web.preparar.apagado"), esperando: t("web.preparar.esperando"), en_marcha: t("web.preparar.en-marcha"),
                    hecho: t("web.preparar.hecho"), error: t("web.preparar.fallido"), parado: t("web.preparar.parado") };

  const estado = { pasos: [], trabajo: null, sondeo: null, fallos: 0, lanzando: false, inicio: {}, sonido: null };
  const SIN_CANCION = "";
  let serie = 0;   // para dar un id distinto a cada control

  function elemento(etiqueta, texto, clase) {
    const e = document.createElement(etiqueta);
    if (texto !== undefined) e.textContent = texto;
    if (clase) e.className = clase;
    return e;
  }

  function plural(n, uno, varios) {
    return `${formatoNumero.format(n)} ${n === 1 ? uno : varios}`;
  }

  // ---------- Entrar en la vista ----------
  async function entrar(proyecto) {
    if (estado.trabajo) return;
    ocultarAviso();
    $("preparar-titulo").textContent = proyecto ? t("web.preparar.preparar-proyecto", { nombre: proyecto.nombre }) : t("web.html.preparar");
    $("preparar-datos").textContent = proyecto
      ? t("web.preparar.datos", { tipo: proyecto.tipoNombre || proyecto.tipo, ruta: proyecto.ruta }) : "";
    mostrarFase("elegir");
    $("pasos").replaceChildren();
    const r = await api("GET", "/api/proyectos/pasos");
    if (!r.ok) {
      mostrarAviso((r.datos && r.datos.mensaje) || t("web.preparar.no-lee-pasos"),
        (r.datos && r.datos.detalle) || "");
      return;
    }
    estado.pasos = r.datos;
    const sonido = await api("GET", "/api/proyectos/sonido");
    estado.sonido = sonido.ok ? sonido.datos : null;
    pintarPasos();
    cargarGrafica();
  }

  async function cargarGrafica() {
    $("preparar-grafica").textContent = t("web.html.comprobando-la-grafica");
    const r = await api("GET", "/api/codificador");
    if (!r.ok) {
      $("preparar-grafica").textContent = t("web.preparar.no-comprueba-grafica");
      return;
    }
    $("preparar-grafica").textContent = r.datos.id.startsWith("lib")
      ? t("web.preparar.codificador-cpu", { texto: r.datos.texto })
      : t("web.preparar.codificador-gpu", { texto: r.datos.texto });
  }

  function mostrarFase(fase) {
    $("vista-preparar").dataset.fase = fase;
    $("preparado").hidden = fase !== "hecho";
    $("preparar-acciones").hidden = fase === "hecho";
    $("empezar-preparar").hidden = fase !== "elegir";
    $("cancelar-preparar").hidden = fase !== "marcha";
    $("cancelar-preparar").disabled = false;
    $("preparar-tecla").hidden = fase !== "marcha";
    for (const b of document.querySelectorAll("#vista-preparar [data-ir]")) b.disabled = fase === "marcha";
  }

  // ---------- Lista de pasos ----------
  function pintarPasos() {
    $("pasos").replaceChildren(...estado.pasos.map((p) => {
      const li = elemento("li", undefined, "paso");
      li.dataset.paso = p.id;
      li.dataset.estado = p.activo ? "listo" : "apagado";
      const fila = elemento("div", undefined, "paso__fila");

      const interruptor = elemento("button", undefined, "interruptor");
      interruptor.type = "button";
      interruptor.setAttribute("role", "switch");
      interruptor.setAttribute("aria-checked", String(p.activo));
      interruptor.setAttribute("aria-labelledby", `paso-${p.id}-nombre`);
      interruptor.setAttribute("aria-describedby", `paso-${p.id}-desc paso-${p.id}-estado`);
      interruptor.append(elemento("span", undefined, "interruptor__bola"));
      interruptor.addEventListener("click", () => alternar(p, li, interruptor));

      const textos = elemento("div", undefined, "paso__textos");
      const nombre = elemento("h3", p.nombre, "paso__nombre");
      nombre.id = `paso-${p.id}-nombre`;
      const desc = elemento("p", p.descripcion, "paso__desc");
      desc.id = `paso-${p.id}-desc`;
      textos.append(nombre, desc);
      if ("solo_pesados" in p.ajustes) {
        textos.append(casilla(p, "solo_pesados", t("web.preparar.solo-pesados")));
      }
      if (p.id === "sincronizar") textos.append(...ajustesSincronizar(p));
      if (p.id === "beats") textos.append(...ajustesBeats(p));
      if (p.id === "transcribir") textos.append(...ajustesVoz(p));
      if (p.id === "analizar") textos.append(...ajustesAnalisis(p));

      const texto = elemento("p", ESTADOS[li.dataset.estado], "paso__estado");
      texto.id = `paso-${p.id}-estado`;
      fila.append(interruptor, textos, texto);

      const marcha = elemento("div", undefined, "paso__marcha");
      marcha.hidden = true;
      const medidor = document.createElement("progress");
      medidor.className = "medidor";
      medidor.setAttribute("aria-labelledby", `paso-${p.id}-nombre`);
      medidor.setAttribute("aria-describedby", `paso-${p.id}-avance`);
      const avance = elemento("p", "", "paso__avance");
      avance.id = `paso-${p.id}-avance`;
      marcha.append(medidor, avance);

      li.append(fila, marcha);
      return li;
    }));
  }

  // ---------- Ajustes de cada paso ----------
  function casilla(p, clave, texto) {
    const etiqueta = elemento("label", undefined, "opcion opcion--paso");
    const control = document.createElement("input");
    control.type = "checkbox";
    control.checked = Boolean(p.ajustes[clave]);
    control.disabled = !p.activo;
    control.addEventListener("change", () => { p.ajustes[clave] = control.checked; });
    etiqueta.append(control, ` ${texto}`);
    return etiqueta;
  }

  function campo(texto, control) {
    const caja = elemento("div", undefined, "campo campo--paso");
    control.id = `ajuste-${serie += 1}`;
    const etiqueta = elemento("label", texto);
    etiqueta.htmlFor = control.id;
    caja.append(etiqueta, control);
    return caja;
  }

  function lista(p, clave, opciones, alCambiar) {
    const control = document.createElement("select");
    for (const [valor, texto] of opciones) {
      const o = elemento("option", texto);
      o.value = String(valor);
      control.append(o);
    }
    control.value = String(p.ajustes[clave] ?? opciones[0][0]);
    control.disabled = !p.activo;
    control.addEventListener("change", () => {
      const elegido = opciones.find(([valor]) => String(valor) === control.value);
      p.ajustes[clave] = elegido ? elegido[0] : opciones[0][0];
      if (alCambiar) alCambiar(control);
    });
    return control;
  }

  function ajustesSincronizar(p) {
    const s = estado.sonido;
    if (!s) return [];
    const plan = elemento("p", s.plan, "paso__plan");
    plan.id = "sincronizar-plan";
    if (!s.ofrecer_cancion) return [plan];
    const ajustes = elemento("div", undefined, "paso__ajustes");
    const cancion = document.createElement("select");
    cancion.append(Object.assign(elemento("option", t("web.preparar.sin-cancion")), { value: SIN_CANCION }));
    for (const a of s.audios) {
      const o = elemento("option", a.carpeta ? `${a.nombre} (${a.carpeta})` : a.nombre);
      o.value = a.ruta;
      cancion.append(o);
    }
    cancion.value = s.cancion || SIN_CANCION;
    cancion.disabled = !p.activo;
    cancion.addEventListener("change", () => elegirCancion(cancion.value || null));
    const anadir = elemento("button", t("web.preparar.anadir-cancion"), "boton boton--secundario");
    anadir.type = "button";
    anadir.disabled = !p.activo;
    anadir.addEventListener("click", anadirCancion);
    const fila = campo(t("web.preparar.cancion"), cancion);
    ajustes.append(fila, anadir);
    const salida = [plan, ajustes];
    if (s.cancion) salida.push(casilla(p, "compactar", t("web.preparar.compactar-pistas")));
    return salida;
  }

  function ajustesBeats(p) {
    const s = estado.sonido;
    if (!s || !s.cancion) {
      const texto = s && s.ofrecer_cancion ? t("web.preparar.elige-cancion")
        : t("web.preparar.no-hay-cancion");
      return [elemento("p", texto, "paso__plan")];
    }
    const ajustes = elemento("div", undefined, "paso__ajustes");
    const desplazar = document.createElement("input");
    desplazar.type = "number";
    desplazar.step = "10";
    desplazar.min = "-2000";
    desplazar.max = "2000";
    desplazar.value = String(p.ajustes.desplazar_ms || 0);
    desplazar.disabled = !p.activo;
    desplazar.setAttribute("aria-describedby", "beats-equivale beats-ayuda");
    const equivale = elemento("span", undefined, "nota");
    equivale.id = "beats-equivale";
    function contarFotogramas() {
      const fps = estado.sonido && estado.sonido.fps;
      const ms = Number(desplazar.value) || 0;
      if (!fps) { equivale.textContent = ""; return; }
      const f = Math.round(ms * fps / 100) / 10;
      const texto = formatoNumero.format(Math.abs(f));
      equivale.textContent = `= ${ms < 0 ? "−" : ""}${texto} ${t(Math.abs(f) === 1 ? "web.preparar.fotograma" : "web.preparar.fotogramas")} `
        + t("web.preparar.a-fps", { valor: formatoNumero.format(Math.round(fps * 1000) / 1000) });
    }
    desplazar.addEventListener("input", contarFotogramas);
    desplazar.addEventListener("change", () => {
      const n = Math.max(-2000, Math.min(2000, Math.round(Number(desplazar.value) || 0)));
      desplazar.value = String(n);
      p.ajustes.desplazar_ms = n;
      contarFotogramas();
    });
    contarFotogramas();
    const cajaDesplazar = campo(t("web.preparar.desplazar"), desplazar);
    const conUnidad = elemento("div", undefined, "campo__con-unidad");
    desplazar.replaceWith(conUnidad);
    conUnidad.append(desplazar, equivale);
    ajustes.append(
      campo(t("web.preparar.marcadores"), lista(p, "cada", [[1, t("web.preparar.cada-beat")], [2, t("web.preparar.cada-dos-beats")], [4, t("web.preparar.cada-compas")]])),
      campo("Tempo", lista(p, "tempo", [["normal", t("web.preparar.tempo-normal")], ["mitad", t("web.preparar.tempo-mitad")], ["doble", t("web.preparar.tempo-doble")]])),
      campo(t("web.preparar.compas-empieza"), lista(p, "primer_tiempo", [[1, "1"], [2, "2"], [3, "3"], [4, "4"]])),
      cajaDesplazar);
    const ayuda = elemento("p", t("web.preparar.desplazar-ayuda")
      + t("web.preparar.ajustes-beats-ayuda"), "nota opcion--paso");
    ayuda.id = "beats-ayuda";
    return [elemento("p", t("web.preparar.beats-de-cancion", { valor: nombreCancion() }), "paso__plan"), ajustes, ayuda];
  }

  function ajustesVoz(p) {
    const fila = elemento("div", undefined, "paso__ajustes");
    fila.append(
      campo(t("web.idioma.etiqueta"), lista(p, "idioma", [["es", t("web.preparar.voz-es")], ["ca", t("web.preparar.voz-ca")], ["en", t("web.preparar.voz-en")],
                                          ["auto", t("web.preparar.voz-auto")]])),
      campo(t("web.preparar.modelo-voz"), lista(p, "modelo", [["auto", t("web.preparar.modelo-auto")],
                                                ["large-v3", t("web.preparar.modelo-large")],
                                                ["medium", "Medium"], ["small", t("web.preparar.modelo-small")]])));
    const ayuda = elemento("p", t("web.preparar.descarga-modelo")
      + t("web.preparar.reusar-transcripcion"), "nota");
    return [fila, ayuda];
  }

  function ajustesAnalisis(p) {
    const nota = document.createElement("input");
    nota.type = "number";
    nota.min = "0";
    nota.max = "100";
    nota.step = "5";
    nota.value = String(p.ajustes.nota_minima ?? 70);
    nota.disabled = !p.activo;
    nota.setAttribute("aria-describedby", "analisis-ayuda");
    nota.addEventListener("change", () => {
      const n = Math.max(0, Math.min(100, Math.round(Number(nota.value) || 0)));
      nota.value = String(n);
      p.ajustes.nota_minima = n;
    });
    const fila = elemento("div", undefined, "paso__ajustes");
    fila.append(campo(t("web.preparar.nota-minima"), nota));
    const ayuda = elemento("p", t("web.preparar.nota-minima-ayuda")
      + t("web.preparar.nota-minima-ayuda-final"), "nota");
    ayuda.id = "analisis-ayuda";
    return [fila, ayuda];
  }

  function nombreCancion() {
    const s = estado.sonido;
    const audio = s && s.audios.find((a) => a.ruta === s.cancion);
    return audio ? audio.nombre : "";
  }

  async function elegirCancion(ruta) {
    const r = await api("POST", "/api/proyectos/cancion", { ruta });
    if (!r.ok) {
      mostrarAviso((r.datos && r.datos.mensaje) || t("web.preparar.cancion-no-cambiada"), (r.datos && r.datos.detalle) || "");
      return;
    }
    estado.sonido = r.datos;
    pintarPasos();
    anunciar(r.datos.plan);
    const control = document.querySelector('#pasos [data-paso="sincronizar"] select');
    if (control) control.focus();
  }

  async function anadirCancion(evento) {
    const boton = evento && evento.currentTarget;
    if (estado.anadiendo) return;   // un doble clic no copia dos veces
    const elegir = window.pywebview && window.pywebview.api && window.pywebview.api.elegir_cancion;
    const origen = elegir ? await elegir() : null;
    if (!origen) return;
    ocultarAviso();
    anunciar(t("web.preparar.cancion-copiando"));
    estado.anadiendo = true;
    if (boton) { boton.disabled = true; boton.setAttribute("aria-busy", "true"); }
    let r;
    try {
      r = await api("POST", "/api/proyectos/cancion/anadir", { origen });
    } finally {
      estado.anadiendo = false;
      if (boton) { boton.disabled = false; boton.removeAttribute("aria-busy"); }
    }
    if (!r.ok) {
      mostrarAviso((r.datos && r.datos.mensaje) || t("web.preparar.cancion-no-anadida"), (r.datos && r.datos.detalle) || "");
      return;
    }
    estado.sonido = r.datos;
    pintarPasos();
    anunciar(t("web.preparar.cancion-anadida", { valor: nombreCancion(), plan: r.datos.plan }));
    const control = document.querySelector('#pasos [data-paso="sincronizar"] select');
    if (control) control.focus();
  }

  function controles(li) {
    return li ? [...li.querySelectorAll(".paso__textos input, .paso__textos select, .paso__textos button")] : [];
  }

  function alternar(paso, li, interruptor) {
    if (estado.trabajo) return;
    paso.activo = !paso.activo;
    interruptor.setAttribute("aria-checked", String(paso.activo));
    li.dataset.estado = paso.activo ? "listo" : "apagado";
    li.querySelector(".paso__estado").textContent = ESTADOS[li.dataset.estado];
    for (const c of controles(li)) c.disabled = !paso.activo;
  }

  function fila(id) {
    return document.querySelector(`#pasos [data-paso="${id}"]`);
  }

  function ponerEstado(id, valor, texto) {
    const li = fila(id);
    if (!li) return;
    li.dataset.estado = valor;
    li.querySelector(".paso__estado").textContent = texto || ESTADOS[valor] || valor;
  }

  // ---------- Empezar, seguir y cancelar ----------
  async function empezar() {
    if (estado.trabajo || estado.lanzando) return;   // un doble clic no lanza dos trabajos
    if (!estado.pasos.some((p) => p.activo)) {
      mostrarAviso(t("web.preparar.sin-pasos-activos"), "");
      return;
    }
    ocultarAviso();
    const pasos = {};
    for (const p of estado.pasos) pasos[p.id] = { ...p.ajustes, activo: p.activo };
    estado.lanzando = true;
    let r;
    try {
      r = await api("POST", "/api/preparar", { pasos });
    } finally {
      estado.lanzando = false;
    }
    if (!r.ok) {
      mostrarAviso((r.datos && r.datos.mensaje) || t("web.proyecto.no-empezo"), (r.datos && r.datos.detalle) || "");
      return;
    }
    estado.trabajo = r.datos.id;
    estado.fallos = 0;
    estado.inicio = { trabajo: Date.now() };
    for (const b of document.querySelectorAll("#pasos .interruptor")) b.disabled = true;
    for (const p of estado.pasos) for (const c of controles(fila(p.id))) c.disabled = true;
    for (const p of estado.pasos) ponerEstado(p.id, p.activo ? "esperando" : "apagado");
    mostrarFase("marcha");
    anunciar(t("web.preparar.preparando"));
    $("cancelar-preparar").focus();
    programar(estado.trabajo);
  }

  function programar(id) {
    estado.sondeo = window.setTimeout(() => consultar(id), PAUSA_SONDEO);
  }

  async function consultar(id) {
    if (estado.trabajo !== id) return;
    const r = await api("GET", `/api/trabajos/${id}`);
    if (estado.trabajo !== id) return;
    if (!r.ok || !r.datos) {
      estado.fallos += 1;
      if (estado.fallos >= FALLOS_MAXIMOS) {
        terminar({ estado: "error", pasos: [], incidencias: [], error: {
          mensaje: t("web.preparar.trabajo-desconectado"),
          detalle: t("web.app.respuesta", { valor: r.status || t("web.app.sin-conexion") }) } });
        return;
      }
      programar(id);
      return;
    }
    estado.fallos = 0;
    pintarMarcha(r.datos);
    if (r.datos.estado === "en_marcha") programar(id);
    else terminar(r.datos);
  }

  function quedan(id, hecho, total) {
    if (!hecho || !total || hecho >= total) return "";
    const inicio = estado.inicio[id];
    if (!inicio) return "";
    const segundos = ((Date.now() - inicio) / 1000 / hecho) * (total - hecho);
    if (segundos < 60) return t("web.preparar.queda-menos-minuto");
    return t("web.preparar.quedan-minutos", { valor: formatoNumero.format(Math.round(segundos / 60)) });
  }

  function pintarMarcha(info) {
    for (const p of info.pasos || []) {
      const li = fila(p.id);
      if (!li) continue;
      const anterior = li.dataset.estado;
      ponerEstado(p.id, p.estado);
      const marcha = li.querySelector(".paso__marcha");
      marcha.hidden = p.estado !== "en_marcha";
      if (p.estado !== "en_marcha") continue;
      if (anterior !== "en_marcha") {
        estado.inicio[p.id] = Date.now();
        anunciar(t("web.preparar.paso-en-marcha", { nombre: p.nombre }));
      }
      const medidor = marcha.querySelector("progress");
      if (p.total) {
        medidor.max = p.total;
        medidor.value = p.hecho;
      } else {
        medidor.removeAttribute("value");
      }
      const texto = info.texto || "";
      marcha.querySelector(".paso__avance").textContent = `${texto}${quedan(p.id, p.hecho, p.total)}`.trim();
    }
  }

  async function cancelar() {
    if (!estado.trabajo) return;
    $("cancelar-preparar").disabled = true;
    anunciar(t("web.app.cancelando"));
    await api("POST", `/api/trabajos/${estado.trabajo}/cancelar`);
  }

  function resumenPaso(id, r, datos) {
    if (!r) return "";
    const partes = [];
    if (id === "cfr") {
      if (r.hechos) partes.push(plural(r.hechos, t("web.preparar.convertido"), t("web.preparar.convertidos")));
      if (r.saltados) partes.push(plural(r.saltados, t("web.preparar.ya-estaba"), t("web.preparar.ya-estaban")));
      if (!r.hechos && !r.saltados && !r.errores.length) partes.push(t("web.preparar.clips-no-necesitaban"));
    } else if (id === "proxies") {
      if (r.hechos) partes.push(plural(r.hechos, t("web.preparar.proxy-hecho"), t("web.preparar.proxies-hechos")));
      if (r.saltados) partes.push(plural(r.saltados, t("web.preparar.ya-estaba"), t("web.preparar.ya-estaban")));
      if (!r.hechos && !r.saltados && !r.errores.length) partes.push(t("web.preparar.clips-no-necesitaban"));
    } else if (id === "xml") {
      partes.push(r.hechos ? t("web.html.xml-creado") : t("web.preparar.xml-no-hacia-falta"));
    } else if (id === "sincronizar") {
      const s = datos || {};
      if (s.colocados) partes.push(t("web.preparar.colocados", { valor: formatoNumero.format(s.colocados.length), valor2: formatoNumero.format(s.total) }));
      else partes.push(t("web.preparar.nada-que-sincronizar"));
    } else if (id === "transcribir") {
      const v = datos || {};
      if (v.transcritos) partes.push(plural(v.transcritos, t("web.preparar.un-clip-transcrito"), t("web.preparar.clips-transcritos")));
      if (v.ya_estaban) partes.push(plural(v.ya_estaban, t("web.preparar.ya-estaba"), t("web.preparar.ya-estaban")));
      if (!v.transcritos && !v.ya_estaban && !r.errores.length) partes.push(t("web.preparar.nada-que-transcribir"));
    } else if (id === "analizar") {
      const a = datos || {};
      if (a.selects) partes.push(plural(a.selects, "select", "selects"));
      else partes.push(a.videos ? t("web.preparar.ningun-tramo") : t("web.preparar.sin-videos"));
      const avisos = (a.avisos || []).reduce((n, x) => n + x.avisos.length, 0);
      if (avisos) partes.push(plural(avisos, t("web.preparar.aviso"), t("web.preparar.avisos")));
    } else if (id === "beats") {
      const b = datos || {};
      partes.push(b.bpm ? t("web.preparar.tempo-final", { valor: formatoNumero.format(b.bpm),
        valor2: plural(b.marcadores, t("web.preparar.marcador"), t("web.preparar.marcadores")) })
        : t("web.preparar.sin-beats"));
    } else {
      partes.push(t("web.preparar.hecho"));
    }
    if (r.errores.length) partes.push(plural(r.errores.length, t("web.preparar.con-error"), t("web.preparar.con-error")));
    const texto = partes.join(", ");
    return texto.charAt(0).toUpperCase() + texto.slice(1);
  }

  function terminar(info) {
    window.clearTimeout(estado.sondeo);
    estado.trabajo = null;
    for (const li of document.querySelectorAll("#pasos .paso")) li.querySelector(".paso__marcha").hidden = true;
    if (info.estado === "terminado") {
      pintarHecho(info);
      return;
    }
    for (const b of document.querySelectorAll("#pasos .interruptor")) b.disabled = false;
    for (const p of estado.pasos) {
      const li = fila(p.id);
      for (const c of controles(li)) c.disabled = !p.activo;
      if (li && li.dataset.estado !== "hecho" && li.dataset.estado !== "parado") {
        ponerEstado(p.id, p.activo ? "listo" : "apagado");
      }
    }
    mostrarFase("elegir");
    if (info.estado === "cancelado") {
      anunciar(t("web.preparar.cancelada"));
      $("empezar-preparar").focus();
    } else {
      const e = info.error || {};
      mostrarAviso(e.mensaje || t("web.app.fallo"), e.detalle || "");
    }
  }

  function pintarHecho(info) {
    const r = info.resultado || {};
    const fallidos = r.fallidos || [];
    for (const p of estado.pasos) {
      const res = (r.pasos || {})[p.id];
      if (!p.activo) ponerEstado(p.id, "apagado");
      else if (res) ponerEstado(p.id, res.errores.length ? "error" : "hecho", resumenPaso(p.id, res, r[p.id]));
    }
    pintarSueltos(r.sincronizar);
    $("preparado-titulo").textContent = fallidos.length ? t("web.preparar.terminada-con-errores") : t("web.html.preparacion-terminada");
    $("preparado-fallidos").hidden = fallidos.length === 0;
    if (fallidos.length) {
      $("preparado-fallidos-titulo").textContent = fallidos.length === 1 ? t("web.preparar.un-clip-con-error")
        : t("web.preparar.clips-con-error", { valor: formatoNumero.format(fallidos.length) });
      $("preparado-fallidos-lista").replaceChildren(...fallidos.map((f) => {
        const item = elemento("li");
        const linea = elemento("p");
        linea.append(elemento("span", f.archivo || f.paso, "fallido__archivo"),
          f.archivo ? ` (${f.paso}): ${f.motivo}` : `: ${f.motivo}`);
        item.append(linea, elemento("p", f.consejo));
        return item;
      }));
    }
    const minutos = Math.round((Date.now() - (estado.inicio.trabajo || Date.now())) / 60000);
    $("preparado-resumen").textContent = `${minutos < 1 ? t("web.preparar.tardo-menos-minuto") : t("web.preparar.tardo-minutos", { valor: formatoNumero.format(minutos) })}. `
      + t("web.proyecto.originales-intactos");
    $("abrir-xml-preparar").hidden = !r.xml;
    const yaContados = fallidos.filter((f) => f.archivo).map((f) => `${t("web.comun.cita", { texto: f.archivo })}:`);
    const revisar = (info.incidencias || []).filter((texto) => !yaContados.some((p) => texto.startsWith(p))
      && !fallidos.some((f) => !f.archivo && texto.startsWith(t("web.preparar.paso-ha-fallado", { paso: f.paso }))));
    $("preparado-incidencias").hidden = revisar.length === 0;
    $("preparado-incidencias-lista").replaceChildren(...revisar.map((texto) => elemento("li", texto)));
    mostrarFase("hecho");
    $("preparado-titulo").focus();
    const sueltos = $("preparado-sueltos").hidden ? ""
      : t("web.preparar.sincronizar-no-colocados", { textContent: $("preparado-sueltos-titulo").textContent });
    anunciar((fallidos.length
      ? t("web.preparar.fin-con-errores-aviso", { textContent: $("preparado-fallidos-titulo").textContent })
      : t("web.preparar.fin-aviso")) + sueltos);
  }

  // Los clips que no se han colocado: qué ha pasado con cada uno y dónde iría, para ponerlo a mano.
  function pintarSueltos(sincronia) {
    const sueltos = ((sincronia && sincronia.fuera) || []).filter((f) => !f.sin_sonido);
    $("preparado-sueltos").hidden = sueltos.length === 0;
    if (!sueltos.length) return;
    $("preparado-sueltos-titulo").textContent = sueltos.length === 1 ? t("web.preparar.un-clip-sin-sincronizar")
      : t("web.preparar.clips-sin-sincronizar", { valor: formatoNumero.format(sueltos.length) });
    $("preparado-sueltos-lista").replaceChildren(...sueltos.map((f) => {
      const item = elemento("li");
      const linea = elemento("p");
      linea.append(elemento("span", f.archivo, "fallido__archivo"), `: ${f.motivo}`);
      let donde = t("web.preparar.oido");
      if (f.tc) {
        donde = t("web.preparar.tc-propuesto", { tc: f.tc });
        if (f.confianza !== null) donde += t("web.preparar.poco-seguro", { confianza: f.confianza });
        donde += f.otro_tc ? t("web.preparar.tc-alternativo", { otro_tc: f.otro_tc }) : ".";
      }
      item.append(linea, elemento("p", donde));
      return item;
    }));
  }

  async function abrir(que) {
    const r = await api("POST", "/api/abrir", { que });
    if (r.ok) anunciar(t("web.proyecto.abriendo"));
    else mostrarAviso((r.datos && r.datos.mensaje) || t("web.proyecto.no-abre"), (r.datos && r.datos.detalle) || "");
  }

  function otraVez() {
    for (const p of estado.pasos) ponerEstado(p.id, p.activo ? "listo" : "apagado");
    for (const b of document.querySelectorAll("#pasos .interruptor")) b.disabled = false;
    for (const p of estado.pasos) for (const c of controles(fila(p.id))) c.disabled = !p.activo;
    mostrarFase("elegir");
    $("preparar-titulo").focus();
  }

  $("empezar-preparar").addEventListener("click", empezar);
  $("cancelar-preparar").addEventListener("click", cancelar);
  $("ver-informe-preparar").addEventListener("click", () => abrir("informe"));
  $("abrir-xml-preparar").addEventListener("click", () => abrir("xml"));
  $("otra-vez-preparar").addEventListener("click", otraVez);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && estado.trabajo && !document.querySelector("dialog[open]")) {
      e.preventDefault();
      cancelar();
    }
  });

  window.preparar = { entrar, ocupado: () => Boolean(estado.trabajo) };
})();
