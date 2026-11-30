// Interacciones comunes: confirmaciones con SweetAlert2 y transiciones de estado vía Fetch.

function obtenerCsrf() {
  const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

// Formularios con data-confirmar: pide confirmación y envía por Fetch (sin recargar a ciegas).
document.addEventListener("submit", async (ev) => {
  const form = ev.target;
  if (!form.matches("form[data-confirmar]")) return;
  ev.preventDefault();

  const r = await Swal.fire({
    title: form.dataset.confirmar,
    text: form.dataset.detalle || "",
    icon: "question",
    showCancelButton: true,
    confirmButtonText: form.dataset.boton || "Sí, continuar",
    cancelButtonText: "Cancelar",
    confirmButtonColor: "#1f4e79",
  });
  if (!r.isConfirmed) return;

  try {
    const resp = await fetch(form.action, {
      method: "POST",
      headers: { "X-CSRFToken": obtenerCsrf(), "Accept": "application/json" },
      body: new FormData(form),
    });
    const datos = await resp.json();
    await Swal.fire({ icon: datos.ok ? "success" : "error", text: datos.mensaje, confirmButtonColor: "#1f4e79" });
    if (datos.ok) window.location.reload();
  } catch (e) {
    form.removeAttribute("data-confirmar");
    form.submit(); // Respaldo sin JS/JSON.
  }
});
