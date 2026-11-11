// Vista Preparar (Fase 4): elegir los pasos, seguir su progreso paso a paso y ver el resultado.
// La lista de pasos es la misma antes, durante y después: cada fila dice cómo va su paso.
"use strict";

(function () {
  const { $, api, anunciar, mostrarAviso, ocultarAviso, formatoNumero } = window.comun;
  const PAUSA_SONDEO = 400;
  const FALLOS_MAXIMOS = 5;
  const ESTADOS = { listo: "Encendido", apagado: "Apagado", esperando: "Esperando", en_marcha: "En marcha",
                    hecho: "Hecho", error: "Ha fallado", parado: "Parado" };

  const estado = { pasos: [], trabajo: null, sondeo: null, fallos: 0, lanzando: false, inicio: {} };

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
    $("preparar-titulo").textContent = proyecto ? `Preparar «${proyecto.nombre}»` : "Preparar";
    $("preparar-datos").textContent = proyecto
      ? `${proyecto.tipoNombre || proyecto.tipo}, en ${proyecto.ruta}` : "";
    mostrarFase("elegir");
    $("pasos").replaceChildren();
    const r = await api("GET", "/api/proyectos/pasos");
    if (!r.ok) {
      mostrarAviso((r.datos && r.datos.mensaje) || "No he podido leer los pasos del proyecto.",
        (r.datos && r.datos.detalle) || "");
      return;
    }
    estado.pasos = r.datos;
    pintarPasos();
    cargarGrafica();
  }

  async function cargarGrafica() {
    $("preparar-grafica").textContent = "Comprobando la gráfica…";
    const r = await api("GET", "/api/codificador");
    if (!r.ok) {
      $("preparar-grafica").textContent = "No he podido comprobar la gráfica: se usará el procesador si hace falta.";
      return;
    }
    $("preparar-grafica").textContent = r.datos.id.startsWith("lib")
      ? `El vídeo se hará con ${r.datos.texto}.`
      : `El vídeo se hará con ${r.datos.texto}. Si falla con algún clip, se repite con el procesador.`;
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
        const etiqueta = elemento("label", undefined, "opcion opcion--paso");
        const casilla = document.createElement("input");
        casilla.type = "checkbox";
        casilla.checked = Boolean(p.ajustes.solo_pesados);
        casilla.disabled = !p.activo;
        casilla.addEventListener("change", () => { p.ajustes.solo_pesados = casilla.checked; });
        etiqueta.append(casilla, " Solo clips pesados (más de 1920×1080, HEVC o 10 bits)");
        textos.append(etiqueta);
      }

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

  function alternar(paso, li, interruptor) {
    if (estado.trabajo) return;
    paso.activo = !paso.activo;
    interruptor.setAttribute("aria-checked", String(paso.activo));
    li.dataset.estado = paso.activo ? "listo" : "apagado";
    li.querySelector(".paso__estado").textContent = ESTADOS[li.dataset.estado];
    const casilla = li.querySelector(".opcion--paso input");
    if (casilla) casilla.disabled = !paso.activo;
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
      mostrarAviso("Enciende al menos un paso para empezar.", "");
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
      mostrarAviso((r.datos && r.datos.mensaje) || "No he podido empezar.", (r.datos && r.datos.detalle) || "");
      return;
    }
    estado.trabajo = r.datos.id;
    estado.fallos = 0;
    estado.inicio = { trabajo: Date.now() };
    for (const b of document.querySelectorAll("#pasos .interruptor, #pasos .opcion--paso input")) b.disabled = true;
    for (const p of estado.pasos) ponerEstado(p.id, p.activo ? "esperando" : "apagado");
    mostrarFase("marcha");
    anunciar("Preparando. Puedes cancelar con la tecla Esc.");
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
          mensaje: "He perdido el contacto con el trabajo. Cierra y vuelve a abrir la app: lo ya hecho no se repite.",
          detalle: `Respuesta ${r.status || "sin conexión"}` } });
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
    if (segundos < 60) return " Queda menos de un minuto.";
    return ` Quedan unos ${formatoNumero.format(Math.round(segundos / 60))} min.`;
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
        anunciar(`${p.nombre}: en marcha.`);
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
    anunciar("Cancelando…");
    await api("POST", `/api/trabajos/${estado.trabajo}/cancelar`);
  }

  function resumenPaso(id, r) {
    if (!r) return "";
    const partes = [];
    if (id === "cfr") {
      if (r.hechos) partes.push(plural(r.hechos, "convertido", "convertidos"));
      if (r.saltados) partes.push(plural(r.saltados, "ya estaba", "ya estaban"));
      if (!r.hechos && !r.saltados && !r.errores.length) partes.push("Ningún clip lo necesitaba");
    } else if (id === "proxies") {
      if (r.hechos) partes.push(plural(r.hechos, "hecho", "hechos"));
      if (r.saltados) partes.push(plural(r.saltados, "ya estaba", "ya estaban"));
      if (!r.hechos && !r.saltados && !r.errores.length) partes.push("Ningún clip lo necesitaba");
    } else if (id === "xml") {
      partes.push(r.hechos ? "XML creado" : "No hacía falta otro");
    } else {
      partes.push("Hecho");
    }
    if (r.errores.length) partes.push(plural(r.errores.length, "con error", "con error"));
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
      const casilla = fila(p.id) && fila(p.id).querySelector(".opcion--paso input");
      if (casilla) casilla.disabled = !p.activo;
      const li = fila(p.id);
      if (li && li.dataset.estado !== "hecho" && li.dataset.estado !== "parado") {
        ponerEstado(p.id, p.activo ? "listo" : "apagado");
      }
    }
    mostrarFase("elegir");
    if (info.estado === "cancelado") {
      anunciar("Preparación cancelada. Lo ya hecho no se repite al volver a empezar.");
      $("empezar-preparar").focus();
    } else {
      const e = info.error || {};
      mostrarAviso(e.mensaje || "Algo ha fallado. La app sigue funcionando.", e.detalle || "");
    }
  }

  function pintarHecho(info) {
    const r = info.resultado || {};
    const fallidos = r.fallidos || [];
    for (const p of estado.pasos) {
      const res = (r.pasos || {})[p.id];
      if (!p.activo) ponerEstado(p.id, "apagado");
      else if (res) ponerEstado(p.id, res.errores.length ? "error" : "hecho", resumenPaso(p.id, res));
    }
    $("preparado-titulo").textContent = fallidos.length ? "Preparación terminada con errores" : "Preparación terminada";
    $("preparado-fallidos").hidden = fallidos.length === 0;
    if (fallidos.length) {
      $("preparado-fallidos-titulo").textContent = fallidos.length === 1 ? "1 clip con error"
        : `${formatoNumero.format(fallidos.length)} clips con error`;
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
    $("preparado-resumen").textContent = `${minutos < 1 ? "Ha tardado menos de un minuto" : `Ha tardado ${formatoNumero.format(minutos)} min`}. `
      + "Los originales no se han tocado.";
    $("abrir-xml-preparar").hidden = !r.xml;
    const yaContados = fallidos.filter((f) => f.archivo).map((f) => `«${f.archivo}»:`);
    const revisar = (info.incidencias || []).filter((t) => !yaContados.some((p) => t.startsWith(p))
      && !fallidos.some((f) => !f.archivo && t.startsWith(`«${f.paso}» ha fallado`)));
    $("preparado-incidencias").hidden = revisar.length === 0;
    $("preparado-incidencias-lista").replaceChildren(...revisar.map((t) => elemento("li", t)));
    mostrarFase("hecho");
    $("preparado-titulo").focus();
    anunciar(fallidos.length
      ? `Preparación terminada con errores: ${$("preparado-fallidos-titulo").textContent}.`
      : "Preparación terminada.");
  }

  async function abrir(que) {
    const r = await api("POST", "/api/abrir", { que });
    if (r.ok) anunciar("Abriendo en el Explorador…");
    else mostrarAviso((r.datos && r.datos.mensaje) || "No he podido abrirlo.", (r.datos && r.datos.detalle) || "");
  }

  function otraVez() {
    for (const p of estado.pasos) ponerEstado(p.id, p.activo ? "listo" : "apagado");
    for (const b of document.querySelectorAll("#pasos .interruptor")) b.disabled = false;
    for (const p of estado.pasos) {
      const casilla = fila(p.id) && fila(p.id).querySelector(".opcion--paso input");
      if (casilla) casilla.disabled = !p.activo;
    }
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
