// Vista «sin proyecto» (Fases 1 y 2): elegir o soltar una carpeta, revisarla o crear su XML.
// Las vistas Proyecto e Importar están en proyecto.js, que usa las ayudas de window.comun.
"use strict";

(function () {
  const $ = (id) => document.getElementById(id);
  const { codigo, t } = window.i18n;
  const clave = document.querySelector('meta[name="clave"]').content;
  const formatoNumero = new Intl.NumberFormat(codigo);
  const NOMBRES_TIPO = { video: t("web.html.video"), audio: t("web.app.audio"), foto: t("web.html.fotos"), otros: t("web.app.otros") };

  const estado = { carpeta: null, trabajo: null, tipo: null, sondeo: null, fallos: 0 };
  const TITULOS = { revisar: t("web.html.revision"), xml: t("web.app.creando-xml") };

  // ---------- API ----------
  async function api(metodo, ruta, cuerpo) {
    const opciones = { method: metodo, headers: { "X-Clave": clave } };
    if (cuerpo !== undefined) {
      opciones.headers["Content-Type"] = "application/json";
      opciones.body = JSON.stringify(cuerpo);
    }
    let respuesta;
    try {
      respuesta = await fetch(ruta, opciones);
    } catch (error) {
      return { ok: false, datos: { mensaje: t("web.app.sin-servidor"), detalle: String(error) } };
    }
    let datos = null;
    try { datos = await respuesta.json(); } catch (_) { datos = null; }
    return { ok: respuesta.ok, status: respuesta.status, datos };
  }

  // ---------- Mensajes ----------
  function anunciar(texto) {
    const region = $("anuncio");
    region.textContent = "";
    window.setTimeout(() => { region.textContent = texto; }, 50);
  }

  function mostrarAviso(mensaje, detalle) {
    $("aviso-texto").textContent = mensaje;
    const plegado = $("aviso-detalle");
    plegado.hidden = !detalle;
    plegado.open = false;
    $("aviso-detalle-texto").textContent = detalle || "";
    $("aviso").hidden = false;
    $("aviso").focus();
  }

  function ocultarAviso() { $("aviso").hidden = true; }

  // ---------- Tamaños ----------
  function tamanoLegible(bytes) {
    const unidades = ["bytes", "KB", "MB", "GB", "TB"];
    let valor = bytes, i = 0;
    while (valor >= 1024 && i < unidades.length - 1) { valor /= 1024; i += 1; }
    const decimales = i === 0 || valor >= 100 ? 0 : 1;
    return `${valor.toLocaleString(codigo, { maximumFractionDigits: decimales, minimumFractionDigits: decimales })} ${unidades[i]}`;
  }

  // ---------- Carpeta ----------
  // «otras»: cuántas carpetas más se soltaron a la vez (solo se usa la primera).
  async function recibirCarpeta(ruta, otras = 0) {
    if (estado.trabajo) { anunciar(t("web.app.trabajo-activo")); return; }
    ocultarAviso();
    const r = await api("POST", "/api/carpeta", { ruta: String(ruta || "") });
    if (!r.ok) {
      const d = r.datos || {};
      mostrarAviso(d.mensaje || t("web.app.carpeta-no-valida"), d.detalle || "");
      return;
    }
    estado.carpeta = r.datos.ruta;
    $("elegida-nombre").textContent = r.datos.nombre;
    $("elegida-ruta").textContent = r.datos.ruta;
    const nota = otras > 0
      ? t("web.app.varias-carpetas", { valor: otras + 1 }) : "";
    $("elegida-nota").textContent = nota;
    $("elegida-nota").hidden = !nota;
    $("elegida").hidden = false;
    $("resultado").hidden = true;
    $("xml").hidden = true;
    $("trabajo").hidden = true;
    $("manual").hidden = true;
    anunciar(t("web.app.carpeta-elegida", { nombre: r.datos.nombre, nota }).trim());
    $("crear-xml").focus();
  }

  async function elegirCarpeta() {
    const nativo = window.pywebview && window.pywebview.api && window.pywebview.api.elegir_carpeta;
    if (nativo) {
      const ruta = await window.pywebview.api.elegir_carpeta();
      if (ruta) await recibirCarpeta(ruta);
      return;
    }
    // Sin la ventana de la app (por ejemplo, en pruebas): escribir la ruta.
    $("manual").hidden = false;
    $("ruta-manual").focus();
  }

  // ---------- Trabajo ----------
  function pintarProgreso(info) {
    const medidor = $("medidor");
    if (info.total) {
      medidor.max = info.total;
      medidor.value = info.hecho;
    } else {
      medidor.removeAttribute("value");
    }
    $("estado").textContent = info.texto;
    $("trabajo").dataset.estado = info.estado;
  }

  function pintarResultado(info) {
    const r = info.resultado;
    const filas = $("resultado-filas");
    filas.replaceChildren();
    for (const [tipo, datos] of Object.entries(r.por_tipo)) {
      const tr = document.createElement("tr");
      const th = document.createElement("th");
      th.scope = "row";
      th.textContent = NOMBRES_TIPO[tipo] || tipo;
      const archivos = document.createElement("td");
      archivos.className = "num";
      archivos.textContent = formatoNumero.format(datos.archivos);
      const tamano = document.createElement("td");
      tamano.className = "num";
      tamano.textContent = tamanoLegible(datos.bytes);
      tr.append(th, archivos, tamano);
      filas.append(tr);
    }
    $("total-archivos").textContent = formatoNumero.format(r.archivos);
    $("total-tamano").textContent = tamanoLegible(r.bytes);

    const lista = $("incidencias-lista");
    lista.replaceChildren(...info.incidencias.map((texto) => {
      const li = document.createElement("li");
      li.textContent = texto;
      return li;
    }));
    $("incidencias").hidden = info.incidencias.length === 0;
    $("resultado").hidden = false;
  }

  function terminarTrabajo(info) {
    window.clearTimeout(estado.sondeo);
    estado.sondeo = null;
    estado.trabajo = null;
    estado.tipoTerminado = estado.tipo;
    estado.tipo = null;
    $("cancelar").hidden = true;
    $("revisar").disabled = false;
    $("crear-xml").disabled = false;
    $("elegir").disabled = false;
    pintarProgreso(info);
    if (info.estado === "terminado" && estado.tipoTerminado === "xml") {
      pintarXml(info);
      const raros = info.incidencias.length ? t("web.app.revisar-incidencias", { length: info.incidencias.length }) : "";
      anunciar(t("web.app.resumen-xml", { valor: formatoNumero.format(info.resultado.clips), raros }));
      $("xml-titulo").focus();
    } else if (info.estado === "terminado") {
      pintarResultado(info);
      const raros = info.incidencias.length ? t("web.app.revisar-raros", { length: info.incidencias.length }) : "";
      anunciar(t("web.app.resumen-revision", { valor: formatoNumero.format(info.resultado.archivos), raros }));
      $("resultado-titulo").focus();
    } else if (info.estado === "cancelado") {
      anunciar(info.texto);
      $("revisar").focus();
    } else {
      const e = info.error || {};
      mostrarAviso(e.mensaje || t("web.app.fallo"), e.detalle || "");
    }
  }

  // Sondeo: una sola petición a la vez (la siguiente se programa al llegar la
  // respuesta) y se descarta cualquier respuesta de un trabajo que ya no es el actual.
  const PAUSA_SONDEO = 300;
  const FALLOS_MAXIMOS = 5;

  function programarConsulta(id) {
    estado.sondeo = window.setTimeout(() => consultar(id), PAUSA_SONDEO);
  }

  async function consultar(id) {
    if (estado.trabajo !== id) return;
    const r = await api("GET", `/api/trabajos/${id}`);
    if (estado.trabajo !== id) return;
    if (!r.ok || !r.datos) {
      estado.fallos += 1;
      if (estado.fallos >= FALLOS_MAXIMOS) {
        terminarTrabajo({ estado: "error", hecho: 0, total: null, texto: t("web.app.sin-respuesta"),
          error: { mensaje: t("web.app.revision-desconectada"),
                   detalle: (r.datos && r.datos.detalle) || t("web.app.respuesta", { valor: r.status || t("web.app.sin-conexion") }) } });
        return;
      }
      programarConsulta(id);
      return;
    }
    estado.fallos = 0;
    if (r.datos.estado === "en_marcha") {
      pintarProgreso(r.datos);
      programarConsulta(id);
    } else {
      terminarTrabajo(r.datos);
    }
  }

  async function lanzar(tipo) {
    if (!estado.carpeta || estado.trabajo) return;
    ocultarAviso();
    for (const id of ["revisar", "crear-xml", "elegir"]) $(id).disabled = true;
    const r = await api("POST", "/api/trabajos", { tipo, ruta: estado.carpeta });
    if (!r.ok) {
      for (const id of ["revisar", "crear-xml", "elegir"]) $(id).disabled = false;
      const d = r.datos || {};
      mostrarAviso(d.mensaje || (tipo === "xml" ? t("web.app.no-empezo-xml")
        : t("web.app.no-empezo-revision")), d.detalle || "");
      return;
    }
    estado.trabajo = r.datos.id;
    estado.tipo = tipo;
    $("trabajo-titulo").textContent = TITULOS[tipo];
    $("resultado").hidden = true;
    $("xml").hidden = true;
    $("trabajo").hidden = false;
    $("cancelar").hidden = false;
    $("cancelar").disabled = false;
    pintarProgreso({ estado: "en_marcha", hecho: 0, total: null, texto: t("web.app.empezando") });
    anunciar(tipo === "xml" ? t("web.app.creando-xml-progreso") : t("web.app.revisando"));
    $("cancelar").focus();
    estado.fallos = 0;
    programarConsulta(estado.trabajo);
  }

  function nombreDeArchivo(ruta) {
    return String(ruta).split(/[\\/]/).pop();
  }

  function pintarXml(info) {
    const r = info.resultado;
    $("xml-archivo").textContent = nombreDeArchivo(r.xml);
    $("fcpxml-archivo").textContent = nombreDeArchivo(r.fcpxml);
    $("xml-carpeta").textContent = t("web.app.guardados", { carpeta: r.carpeta });
    const partes = [t("web.app.videos-en-secuencia", { valor: formatoNumero.format(r.clips) })];
    if (r.audios) partes.push(t("web.app.audio-en-bin", { valor: formatoNumero.format(r.audios) }));
    if (r.fotos) partes.push(t("web.app.fotos-fuera-xml", { valor: formatoNumero.format(r.fotos) }));
    $("xml-resumen").textContent = partes.join(" · ") + ".";
    $("xml-incidencias-lista").replaceChildren(...info.incidencias.map((texto) => {
      const li = document.createElement("li");
      li.textContent = texto;
      return li;
    }));
    $("xml-incidencias").hidden = info.incidencias.length === 0;
    $("xml").hidden = false;
  }

  async function abrirSalida() {
    const r = await api("POST", "/api/abrir-salida", {});
    if (r.ok) anunciar(t("web.app.abriendo-carpeta"));
    else mostrarAviso(t("web.app.no-abre-carpeta"), (r.datos && r.datos.detalle) || "");
  }

  async function cancelar() {
    if (!estado.trabajo) return;
    $("cancelar").disabled = true;
    $("estado").textContent = t("web.app.cancelando");
    await api("POST", `/api/trabajos/${estado.trabajo}/cancelar`);
  }

  // ---------- Acerca de ----------
  async function abrirAcerca() {
    const dialogo = $("acerca");
    $("idioma").value = codigo;
    $("idioma-error").textContent = "";
    const r = await api("GET", "/api/acerca");
    const datos = $("acerca-datos");
    datos.replaceChildren();
    const fila = (titulo, valor) => {
      const dt = document.createElement("dt");
      dt.textContent = titulo;
      const dd = document.createElement("dd");
      dd.textContent = valor;
      datos.append(dt, dd);
    };
    if (r.ok) {
      fila(t("web.app.version"), r.datos.version);
      for (const h of r.datos.herramientas) fila(h.nombre, h.version || t("web.app.no-encontrado"));
      $("acerca-carpeta").textContent = r.datos.carpeta_licencias;
      $("acerca-licencias").replaceChildren(...r.datos.licencias.map((n) => {
        const li = document.createElement("li");
        li.textContent = n;
        return li;
      }));
    } else {
      fila(t("web.app.estado"), t("web.app.no-lee-datos"));
    }
    dialogo.showModal();
    $("cerrar-acerca").focus();
  }

  async function aplicarIdioma(evento) {
    evento.preventDefault();
    const elegido = $("idioma").value;
    if (elegido === codigo) return;
    const boton = evento.submitter;
    if (boton) boton.disabled = true;
    const r = await api("POST", "/api/textos", { codigo: elegido });
    if (r.ok) {
      window.location.reload();
      return;
    }
    $("idioma-error").textContent = t(r.datos?.clave || "web.idioma.no-guardado");
    if (boton) boton.disabled = false;
  }

  // ---------- Arrastrar y soltar ----------
  // Dentro de la app, Python recibe la ruta real y llama a asistente.recibirCarpeta().
  let profundidad = 0;
  const marcarZonas = (encima) => { for (const z of document.querySelectorAll(".zona")) z.classList.toggle("esta-encima", encima); };
  document.addEventListener("dragenter", (e) => { e.preventDefault(); profundidad += 1; marcarZonas(true); });
  document.addEventListener("dragleave", () => { profundidad = Math.max(0, profundidad - 1); if (!profundidad) marcarZonas(false); });
  document.addEventListener("dragover", (e) => { e.preventDefault(); });
  document.addEventListener("drop", (e) => {
    e.preventDefault();
    profundidad = 0;
    marcarZonas(false);
    if (!window.pywebview) {
      mostrarAviso(t("web.app.arrastre-sin-ruta"), "");
    }
  });

  // ---------- Enlaces ----------
  $("elegir").addEventListener("click", elegirCarpeta);
  $("manual").addEventListener("submit", (e) => { e.preventDefault(); recibirCarpeta($("ruta-manual").value); });
  $("revisar").addEventListener("click", () => lanzar("revisar"));
  $("crear-xml").addEventListener("click", () => lanzar("xml"));
  $("abrir-salida").addEventListener("click", abrirSalida);
  $("cancelar").addEventListener("click", cancelar);
  $("abrir-acerca").addEventListener("click", abrirAcerca);
  $("form-idioma").addEventListener("submit", aplicarIdioma);
  $("acerca").addEventListener("close", () => $("abrir-acerca").focus());
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && estado.trabajo && !$("acerca").open) { e.preventDefault(); cancelar(); }
  });

  function soltadoSinRuta() {
    mostrarAviso(t("web.app.no-lee-arrastre"), "");
  }

  window.asistente = { recibirCarpeta, soltadoSinRuta };
  window.comun = { $, api, anunciar, mostrarAviso, ocultarAviso, tamanoLegible, formatoNumero };
})();
