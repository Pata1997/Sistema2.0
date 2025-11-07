// --- Arqueo de Caja: Exportar PDF ---
document.addEventListener('DOMContentLoaded', function() {
  const formArqueoCaja = document.getElementById('formArqueoCaja');
  const btnExportarArqueoPDF = document.getElementById('btnExportarArqueoPDF');
  if (formArqueoCaja && btnExportarArqueoPDF) {
    btnExportarArqueoPDF.addEventListener('click', function(e) {
      const desde = formArqueoCaja.fecha_desde.value;
      const hasta = formArqueoCaja.fecha_hasta.value;
      if (!desde || !hasta) {
        alert('Por favor ingrese ambas fechas para exportar el PDF.');
        e.preventDefault();
        return;
      }
      // Construir la URL para exportar el PDF
      const url = `/reports/arqueo_caja/pdf?fecha_desde=${desde}&fecha_hasta=${hasta}`;
      btnExportarArqueoPDF.setAttribute('href', url);
    });
  }
});
document.addEventListener('DOMContentLoaded', function() {
  // Validar formularios antes de enviar
  
  const validarFechas = (desde, hasta) => {
    if (!desde || !hasta) {
      alert('Por favor ingrese ambas fechas.');
      return false;
    }
    if (desde > hasta) {
      alert('La fecha "Desde" no puede ser mayor que "Hasta".');
      return false;
    }
    return true;
  };

  // Flujo de Caja
  const formFlujoCaja = document.getElementById('formFlujoCaja');
  formFlujoCaja.addEventListener('submit', function(e) {
    const desde = this.fecha_desde.value;
    const hasta = this.fecha_hasta.value;
    if (!validarFechas(desde, hasta)) e.preventDefault();
  });

  // Rentabilidad
  const formRentabilidad = document.getElementById('formRentabilidad');
  formRentabilidad.addEventListener('submit', function(e) {
    const desde = this.fecha_desde.value;
    const hasta = this.fecha_hasta.value;
    if (!validarFechas(desde, hasta)) e.preventDefault();
  });

  // Compras por Proveedor
  const formComprasProveedor = document.getElementById('formComprasProveedor');
  formComprasProveedor.addEventListener('submit', function(e) {
    const includeAll = this.include_all.checked;
    const supplier = this.supplier_id.value;
    if (!includeAll && !supplier) {
      alert('Por favor seleccione un proveedor o marque "Incluir todos los proveedores".');
      e.preventDefault();
    }
  });
});
