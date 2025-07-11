document.addEventListener('DOMContentLoaded', function () {

    // Abrir modal Ventas por Período
    const btnVentasPorPeriodo = document.getElementById('btnVentasPorPeriodo');
    if (btnVentasPorPeriodo) {
        btnVentasPorPeriodo.addEventListener('click', function (e) {
            e.preventDefault();
            const modal = new bootstrap.Modal(document.getElementById('modalVentasPeriodo'));
            modal.show();
        });
    }

    // Abrir modal Ventas por Cliente
    const btnVentasPorCliente = document.getElementById('btnVentasPorCliente');
    if (btnVentasPorCliente) {
        btnVentasPorCliente.addEventListener('click', function (e) {
            e.preventDefault();
            const modal = new bootstrap.Modal(document.getElementById('modalVentasCliente'));
            modal.show();
        });
    }

    // Descargar PDF Productos Más Vendidos directo
    const btnProductosMasVendidos = document.getElementById('btnProductosMasVendidos');
    if (btnProductosMasVendidos) {
        btnProductosMasVendidos.addEventListener('click', function (e) {
            e.preventDefault();
            window.open('/reports/sales/top-products', '_blank');
        });
    }

    // Formulario: Ventas por Período (exportar PDF)
    const formPeriodo = document.getElementById('formVentasPeriodo');
    if (formPeriodo) {
        formPeriodo.addEventListener('submit', function (e) {
            e.preventDefault();

            const start_date = formPeriodo.querySelector('input[name="start_date"]').value;
            const end_date = formPeriodo.querySelector('input[name="end_date"]').value;
            const cliente = formPeriodo.querySelector('input[name="cliente"]')?.value.trim() || '';
            const vendedor = formPeriodo.querySelector('input[name="vendedor"]')?.value.trim() || '';

            if (!start_date || !end_date) {
                alert("Debe completar las fechas Desde y Hasta");
                return;
            }

            let url = `/reports/sales/periodo?start_date=${encodeURIComponent(start_date)}&end_date=${encodeURIComponent(end_date)}`;
            if (cliente) url += `&cliente=${encodeURIComponent(cliente)}`;
            if (vendedor) url += `&vendedor=${encodeURIComponent(vendedor)}`;

            window.open(url, '_blank');

            // Cerrar modal
            const modal = bootstrap.Modal.getInstance(document.getElementById('modalVentasPeriodo'));
            if (modal) modal.hide();
        });
    }

    // Formulario: Ventas por Cliente (exportar PDF)
    const formCliente = document.getElementById('formVentasCliente');
    if (formCliente) {
        formCliente.addEventListener('submit', function (e) {
            e.preventDefault();

            const start_date = formCliente.querySelector('input[name="start_date"]').value;
            const end_date = formCliente.querySelector('input[name="end_date"]').value;
            const cliente = formCliente.querySelector('input[name="cliente"]')?.value.trim() || '';
            const detalle = formCliente.querySelector('select[name="detalle"]')?.value || 'no';

            if (!start_date || !end_date) {
                alert("Debe completar las fechas Desde y Hasta");
                return;
            }

            let url = `/reports/sales/by-client?start_date=${encodeURIComponent(start_date)}&end_date=${encodeURIComponent(end_date)}&detalle=${encodeURIComponent(detalle)}`;
            if (cliente) url += `&cliente=${encodeURIComponent(cliente)}`;

            window.open(url, '_blank');

            // Cerrar modal
            const modal = bootstrap.Modal.getInstance(document.getElementById('modalVentasCliente'));
            if (modal) modal.hide();
        });
    }

    // --- Buscador dinámico de proveedor para Reporte Compras por Proveedor ---
    const supplierSearchReport = document.getElementById('supplierSearchReport');
    const supplierResultsReport = document.getElementById('supplierResultsReport');
    const supplierIdReport = document.getElementById('supplierIdReport');
    const allSuppliersCheckbox = document.getElementById('allSuppliers');

    if (supplierSearchReport) {
        supplierSearchReport.addEventListener('input', async function () {
            const term = this.value.trim();
            if (term.length < 2) {
                supplierResultsReport.innerHTML = '';
                supplierIdReport.value = '';
                return;
            }
            try {
                const res = await fetch(`/api/suppliers/search?q=${encodeURIComponent(term)}`);
                const data = await res.json();
                supplierResultsReport.innerHTML = '';
                data.forEach(supplier => {
                    const li = document.createElement('li');
                    li.className = 'list-group-item list-group-item-action';
                    li.textContent = `${supplier.name} (${supplier.ruc})`;
                    li.addEventListener('click', () => {
                        supplierSearchReport.value = supplier.name;
                        supplierIdReport.value = supplier.id;
                        supplierResultsReport.innerHTML = '';
                        allSuppliersCheckbox.checked = false;
                    });
                    supplierResultsReport.appendChild(li);
                });
            } catch (error) {
                console.error('Error buscando proveedores:', error);
            }
        });
        // Limpiar selección si se marca "Incluir todos"
        if (allSuppliersCheckbox) {
            allSuppliersCheckbox.addEventListener('change', function () {
                if (this.checked) {
                    supplierSearchReport.value = '';
                    supplierIdReport.value = '';
                    supplierResultsReport.innerHTML = '';
                }
            });
        }
    }

});
