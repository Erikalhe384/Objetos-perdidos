// Interacciones comunes: confirmaciones con SweetAlert2 y transiciones de estado vía Fetch.

const COLOR_MARCA = "#1c3557";

function obtenerCsrf() {
  const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

async function enviarJson(form, datos) {
  const resp = await fetch(form.action, {
    method: "POST",
    headers: { "X-CSRFToken": obtenerCsrf(), "Accept": "application/json" },
    body: datos,
  });
  return resp.json();
}

function respaldo(form) {
  // Sin JSON (error de red, sesión vencida...): envío normal del formulario.
  form.removeAttribute("data-confirmar");
  form.removeAttribute("data-ajax");
  form.submit();
}

document.addEventListener("submit", async (ev) => {
  const form = ev.target;

  // Formularios con data-confirmar: piden confirmación (y un motivo opcional con data-motivo).
  if (form.matches("form[data-confirmar]")) {
    ev.preventDefault();
    const opciones = {
      title: form.dataset.confirmar,
      text: form.dataset.detalle || "",
      icon: "question",
      showCancelButton: true,
      confirmButtonText: form.dataset.boton || "Sí, continuar",
      cancelButtonText: "Volver",
      confirmButtonColor: COLOR_MARCA,
    };
    if (form.dataset.motivo) {
      Object.assign(opciones, {
        input: "textarea",
        inputPlaceholder: form.dataset.motivo,
        inputAttributes: { maxlength: 300, "aria-label": "Motivo" },
      });
    }
    const r = await Swal.fire(opciones);
    if (!r.isConfirmed) return;

    const datos = new FormData(form);
    if (form.dataset.motivo) datos.set("motivo", r.value || "");
    try {
      const res = await enviarJson(form, datos);
      await Swal.fire({ icon: res.ok ? "success" : "error", text: res.mensaje, confirmButtonColor: COLOR_MARCA });
      if (res.ok) window.location.reload();
    } catch (e) {
      if (form.dataset.motivo) {
        const campo = document.createElement("input");
        Object.assign(campo, { type: "hidden", name: "motivo", value: r.value || "" });
        form.appendChild(campo);
      }
      respaldo(form);
    }
    return;
  }

  // Formularios con data-ajax (PIN): envío directo y resultado sin recargar.
  if (form.matches("form[data-ajax]")) {
    ev.preventDefault();
    const boton = form.querySelector("button");
    boton.disabled = true;
    try {
      const res = await enviarJson(form, new FormData(form));
      await Swal.fire({ icon: res.ok ? "success" : "error", text: res.mensaje, confirmButtonColor: COLOR_MARCA });
      if (res.ok || res.restantes === 0) {
        window.location.reload();
      } else {
        form.reset();
        form.querySelector("input[name=pin]")?.focus();
        if (res.restantes !== undefined) {
          const n = form.parentElement.querySelector("strong");
          if (n) n.textContent = res.restantes;
        }
      }
    } catch (e) {
      respaldo(form);
    } finally {
      boton.disabled = false;
    }
  }
});

// Campo de PIN: solo dígitos.
document.addEventListener("input", (ev) => {
  if (ev.target.matches(".input-pin")) ev.target.value = ev.target.value.replace(/\D/g, "").slice(0, 4);
});

// Barra del módulo en pantallas angostas: centrar la pestaña activa y marcar con un
// degradado el borde por donde quedan más pestañas.
(() => {
  const barra = document.querySelector(".pestanas-modulo");
  if (!barra) return;
  const activa = barra.querySelector(".active");
  if (activa) barra.scrollLeft = activa.parentElement.offsetLeft - (barra.clientWidth - activa.offsetWidth) / 2;
  const bordes = () => {
    const resto = barra.scrollWidth - barra.clientWidth - barra.scrollLeft;
    barra.classList.toggle("hay-izq", barra.scrollLeft > 4);
    barra.classList.toggle("hay-der", resto > 4);
  };
  barra.addEventListener("scroll", bordes, { passive: true });
  window.addEventListener("resize", bordes);
  bordes();
})();
