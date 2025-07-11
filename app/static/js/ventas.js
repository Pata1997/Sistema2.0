document.addEventListener('DOMContentLoaded', () => {
  console.log('INICIO SCRIPT ventas.js');
  // Inputs y elementos UI
  const invoiceNumberInput = document.getElementById('invoiceNumber');
  const customerRucInput = document.getElementById('customerRuc');
  const customerNameDisplay = document.getElementById('customerName');
  const customerIdHidden = document.getElementById('customerId');

  const productSearchInput = document.getElementById('productSearch');
  const quantityInput = document.getElementById('quantity');
  const addProductBtn = document.getElementById('addProduct');
  const productsTableBody = document.getElementById('productsTableBody');
  const emptyProductsDiv = document.getElementById('emptyProducts');

  const subtotalDisplay = document.getElementById('subtotalDisplay');
  const iva5Display = document.getElementById('iva5Display');
  const iva10Display = document.getElementById('iva10Display');
  const totalDisplay = document.getElementById('totalDisplay');

  const paymentCashInput = document.getElementById('paymentCash');
  const paymentCardInput = document.getElementById('paymentCard');
  const paymentDifferenceInput = document.getElementById('paymentDifference');
  const completeSaleBtn = document.getElementById('completeSale');

  // NUEVO: Botón para guardar pedido sin cobrar
  const saveOrderBtn = document.getElementById('saveOrder');

  const notesInput = document.getElementById('notes');
  const successModalEl = document.getElementById('successModal');
  const successModal = successModalEl ? new bootstrap.Modal(successModalEl) : null;
  const completedInvoiceNumberSpan = document.getElementById('completedInvoiceNumber');
  const completedSaleIdSpan = document.getElementById('completedSaleId'); 
  const modalChangeSpan = document.getElementById('modalChangeDisplay');

  if (modalChangeSpan) modalChangeSpan.textContent = '--';

  if (!window.products) window.products = [];
  const saleItems = [];

  // Estado para distinguir si es pedido (true) o venta inmediata (false)
  let isOrder = false;
  let ventaCompletada = false; // Flag para bloquear actualización del vuelto por inputs

  // --- Evento para limpiar el vuelto SOLO al cerrar el modal de éxito ---
  if(successModalEl) {
    successModalEl.addEventListener('hidden.bs.modal', function() {
      console.log('RESET SPAN AL CERRAR MODAL, valor antes de limpiar:', modalChangeSpan ? modalChangeSpan.textContent : 'N/A');
      if(modalChangeSpan) modalChangeSpan.textContent = '--';
      ventaCompletada = false; // Permitir actualización normal
    });
    successModalEl.addEventListener('shown.bs.modal', function() {
      ventaCompletada = true; // Bloquear actualización del vuelto por inputs
    });
  }

  // Obtener próximo número de factura
  if(invoiceNumberInput) {
    console.log('Solicitando número de factura...');
    fetch('/api/next-invoice-number')
      .then(res => res.json())
      .then(data => {
        console.log('Número de factura recibido:', data.invoice_number);
        invoiceNumberInput.value = data.invoice_number || '001-001-0000001';
      })
      .catch(() => {
        console.log('Error al obtener número de factura');
        invoiceNumberInput.value = '001-001-0000001';
      });
  }

  // Obtener el order_id si viene de un pedido
  const orderIdInput = document.getElementById('orderId');
  let orderId = '';
  if (window.order_id) {
    orderId = window.order_id;
    if(orderIdInput) orderIdInput.value = orderId;
  } else if(orderIdInput) {
    orderId = orderIdInput.value;
  }

  // --- FUNCIONES DE BÚSQUEDA CLIENTE, AGREGAR PRODUCTOS, RENDER, ETC. ---
  let searchTimeout;
  if(customerRucInput) {
    customerRucInput.addEventListener('input', () => {
      clearTimeout(searchTimeout);
      const ruc = customerRucInput.value.trim();
      console.log('Input RUC:', ruc);

      // Validar que el RUC tenga formato completo: 7 u 8 dígitos + '-' + 1 dígito
      const rucRegex = /^[0-9]{7,8}-[0-9]$/;
      if (!rucRegex.test(ruc)) {
        if (customerNameDisplay) customerNameDisplay.textContent = 'Ingrese RUC completo con dígito verificador';
        if (customerIdHidden) customerIdHidden.value = '';
        return; // No hace la búsqueda si formato incorrecto
      }

      searchTimeout = setTimeout(() => {
        console.log('Buscando cliente por RUC:', ruc);
        fetch(`/api/clientes?ruc=${encodeURIComponent(ruc)}`)
          .then(res => {
            if (!res.ok) throw new Error('Cliente no encontrado');
            return res.json();
          })
          .then(data => {
            console.log('Cliente encontrado:', data);
            if (customerNameDisplay) customerNameDisplay.textContent = data.name || '';
            if (customerIdHidden) customerIdHidden.value = data.id || '';
          })
          .catch(() => {
            console.log('Cliente no encontrado');
            if (customerNameDisplay) customerNameDisplay.textContent = 'Cliente no encontrado';
            if (customerIdHidden) customerIdHidden.value = '';
          });
      }, 500);
    });
  }

  if(addProductBtn) {
    addProductBtn.addEventListener('click', () => {
      const search = productSearchInput ? productSearchInput.value.trim().toLowerCase() : '';
      const quantity = quantityInput ? parseInt(quantityInput.value) : 1;
      if (!search) return alert('Por favor, busca un producto por código o nombre.');
      if (quantity <= 0) return alert('La cantidad debe ser mayor que cero.');

      const product = window.products.find(p =>
        p.code.toLowerCase() === search || p.name.toLowerCase() === search
      );
      if (!product) return alert('Producto no encontrado.');
      if (product.stock_current < quantity) return alert('No hay suficiente stock para este producto.');

      const existingIndex = saleItems.findIndex(i => i.product_id === product.id);
      if (existingIndex >= 0) {
        saleItems[existingIndex].quantity += quantity;
        saleItems[existingIndex].subtotal = saleItems[existingIndex].quantity * saleItems[existingIndex].unit_price;
      } else {
        saleItems.push({
          product_id: product.id,
          code: product.code,
          name: product.name,
          quantity: quantity,
          unit_price: parseFloat(product.sale_price),
          subtotal: quantity * parseFloat(product.sale_price),
          iva_type: product.iva_type
        });
      }

      if(productSearchInput) productSearchInput.value = '';
      if(quantityInput) quantityInput.value = 1;
      renderProductsTable();
      updateCompleteButtonState();
      console.log('Producto agregado:', product, 'Cantidad:', quantity, 'Items:', saleItems);
    });
  }

  function renderProductsTable() {
    if(!productsTableBody || !emptyProductsDiv) return;
    productsTableBody.innerHTML = '';
    if (saleItems.length === 0) {
      emptyProductsDiv.style.display = 'block';
      if(completeSaleBtn) completeSaleBtn.disabled = true;
      if(saveOrderBtn) saveOrderBtn.disabled = true;
      updateTotals();
      return;
    }
    emptyProductsDiv.style.display = 'none';

    saleItems.forEach((item, index) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>${item.code}</td>
        <td>${item.name}</td>
        <td>${item.quantity}</td>
        <td>${formatCurrency(item.unit_price)}</td>
        <td>${item.iva_type}%</td>
        <td>${formatCurrency(item.subtotal)}</td>
        <td>
          <button class="btn btn-sm btn-danger btn-remove" data-index="${index}">
            <i class="fas fa-trash"></i>
          </button>
        </td>
      `;
      productsTableBody.appendChild(tr);
    });

    document.querySelectorAll('.btn-remove').forEach(btn => {
      btn.addEventListener('click', e => {
        const idx = parseInt(e.currentTarget.dataset.index);
        saleItems.splice(idx, 1);
        renderProductsTable();
        updateCompleteButtonState();
      });
    });

    updateTotals();
    console.log('Renderizando tabla de productos:', saleItems);
  }

  function updateTotals() {
    let subtotal = 0, iva5 = 0, iva10 = 0;

    saleItems.forEach(item => {
      subtotal += item.subtotal;
      if (item.iva_type === '5') iva5 += item.subtotal / 21;
      else if (item.iva_type === '10') iva10 += item.subtotal / 11;
    });

    const total = subtotal;

    if(subtotalDisplay) subtotalDisplay.textContent = formatCurrency(subtotal);
    if(iva5Display) iva5Display.textContent = formatCurrency(Math.round(iva5));
    if(iva10Display) iva10Display.textContent = formatCurrency(Math.round(iva10));
    if(totalDisplay) totalDisplay.textContent = formatCurrency(total);
    updateDifferenceDisplay(total);
    console.log('Totales calculados:', {subtotal, iva5, iva10, total});
    return total;
  }

  function updateDifferenceDisplay(total) {
    const cash = paymentCashInput ? parseFloat(paymentCashInput.value) || 0 : 0;
    const card = paymentCardInput ? parseFloat(paymentCardInput.value) || 0 : 0;
    const paid = cash + card;
    const difference = paid - total;
    const change = difference > 0 ? difference : 0;

    if (paymentDifferenceInput) {
      paymentDifferenceInput.value = formatCurrency(difference);
      paymentDifferenceInput.classList.remove('text-danger', 'text-success', 'text-muted');
      if (difference > 0) paymentDifferenceInput.classList.add('text-success');
      else if (difference < 0) paymentDifferenceInput.classList.add('text-danger');
      else paymentDifferenceInput.classList.add('text-muted');
    }
    // Solo actualizar el vuelto si NO está el modal abierto por venta completada
    if (modalChangeSpan && !ventaCompletada) {
      modalChangeSpan.textContent = formatCurrency(change);
      console.log('Diferencia/Pago:', {cash, card, paid, difference, change});
    } else if (ventaCompletada) {
      console.log('Vuelto bloqueado por venta completada, no se actualiza por inputs');
    }
  }

  function formatCurrency(value) {
    return `₲ ${value.toLocaleString('es-PY', { minimumFractionDigits: 0 })}`;
  }

  function setupPaymentInput(input) {
    if(!input) return;
    input.addEventListener('focus', () => {
      if (parseFloat(input.value) === 0) {
        input.value = '';
      }
    });
    input.addEventListener('blur', () => {
      if (input.value.trim() === '' || isNaN(parseFloat(input.value))) {
        input.value = '0';
      }
    });
  }

  setupPaymentInput(paymentCashInput);
  setupPaymentInput(paymentCardInput);

  if(paymentCashInput && paymentCardInput) {
    [paymentCashInput, paymentCardInput].forEach(input => {
      input.addEventListener('input', () => {
        updateCompleteButtonState();
        updateDifferenceDisplay(updateTotals());
      });
    });
  }

  function updateCompleteButtonState() {
    const total = updateTotals();
    const paid = (paymentCashInput ? parseFloat(paymentCashInput.value) : 0) + (paymentCardInput ? parseFloat(paymentCardInput.value) : 0);
    if(completeSaleBtn) completeSaleBtn.disabled = saleItems.length === 0 || paid < total;
    if(saveOrderBtn) saveOrderBtn.disabled = saleItems.length === 0;
  }

  // --- NUEVO: Guardar pedido sin cobrar ---
  if(saveOrderBtn) {
    saveOrderBtn.addEventListener('click', () => {
      if (saleItems.length === 0) return alert('Agrega productos al pedido.');
      isOrder = true; // es pedido pendiente, no venta
      saveOrder();
    });
  }

  function saveOrder() {
    console.log('Guardando pedido:', saleItems);
    const data = {
      invoice_number: invoiceNumberInput ? invoiceNumberInput.value : '',
      customer_id: customerIdHidden ? customerIdHidden.value || null : null,
      payment_breakdown: { efectivo: 0, tarjeta: 0 }, // No pago ahora
      notes: notesInput ? notesInput.value : '',
      items: saleItems.map(i => ({
        product_id: i.product_id,
        quantity: i.quantity,
        unit_price: i.unit_price,
        iva_type: i.iva_type
      })),
      is_order: true
    };

    fetch('/sales/new', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    })
      .then(res => res.json())
      .then(resp => {
        console.log('Respuesta backend pedido:', resp);
        if (resp.success) {
          if(completedInvoiceNumberSpan) completedInvoiceNumberSpan.textContent = resp.invoice_number;
          if(completedSaleIdSpan) completedSaleIdSpan.textContent = resp.sale_id;
          if(successModal) successModal.show();
          resetForm();
          isOrder = false;
        } else {
          alert('Error al guardar pedido: ' + (resp.error || 'desconocido'));
        }
      })
      .catch(err => {
        console.log('Error al guardar pedido:', err);
        alert('Error en la comunicación con el servidor.');
      });
  }

  // --- Modificar evento venta para diferenciar pedido o venta ---
  if(completeSaleBtn) {
    completeSaleBtn.addEventListener('click', () => {
      if (saleItems.length === 0) return alert('Agrega productos a la venta.');
      const total = updateTotals();
      const cash = paymentCashInput ? parseFloat(paymentCashInput.value) || 0 : 0;
      const card = paymentCardInput ? parseFloat(paymentCardInput.value) || 0 : 0;
      const paid = cash + card;
      if (paid < total) return alert('El pago total no cubre el total de la venta.');

      // isOrder = false; // es venta inmediata
      submitSale();
    });
  }

  function submitSale() {
    console.log('Enviando venta:', saleItems);
    const cash = paymentCashInput ? parseFloat(paymentCashInput.value) || 0 : 0;
    const card = paymentCardInput ? parseFloat(paymentCardInput.value) || 0 : 0;
    const data = {
      invoice_number: invoiceNumberInput ? invoiceNumberInput.value : '',
      customer_id: customerIdHidden ? customerIdHidden.value || null : null,
      payment_breakdown: { efectivo: cash, tarjeta: card },
      notes: notesInput ? notesInput.value : '',
      items: saleItems.map(i => ({
        product_id: i.product_id,
        quantity: i.quantity,
        unit_price: i.unit_price,
        iva_type: i.iva_type
      })),
      is_order: false,
      order_id: orderId || undefined
    };

    fetch('/sales/new', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    })
      .then(res => res.json())
      .then(resp => {
        console.log('Respuesta backend venta:', resp);
        if (resp.success) {
          if(completedInvoiceNumberSpan) completedInvoiceNumberSpan.textContent = resp.invoice_number;
          if(completedSaleIdSpan) completedSaleIdSpan.textContent = resp.sale_id;
          // Log para depuración del vuelto
          console.log('ANTES DE MODAL: resp.vuelto =', resp.vuelto, 'modalChangeSpan:', modalChangeSpan);
          // Mostrar el vuelto REAL retornado por el backend
          if(modalChangeSpan && typeof resp.vuelto !== 'undefined') {
            modalChangeSpan.textContent = formatCurrency(resp.vuelto);
            console.log('DESPUÉS DE SETEAR SPAN:', modalChangeSpan.textContent);
          }
          if(successModal) successModal.show();
          // Esperar a que el modal esté completamente visible antes de resetear el formulario
          setTimeout(() => { resetForm(); }, 500); // 500ms para asegurar que el modal se muestre
        } else {
          alert('Error al registrar venta: ' + (resp.error || 'desconocido'));
        }
      })
      .catch(err => {
        console.log('Error al registrar venta:', err);
        alert('Error en la comunicación con el servidor.');
        console.error(err);
      });
  }

  // --- Función para resetear formulario (común a pedido y venta) ---
  function resetForm() {
    console.log('Reseteando formulario...');
    saleItems.length = 0;
    renderProductsTable();
    if(paymentCashInput) paymentCashInput.value = '0';
    if(paymentCardInput) paymentCardInput.value = '0';
    if(paymentDifferenceInput) paymentDifferenceInput.value = '';
    if(notesInput) notesInput.value = '';
    if(customerRucInput) customerRucInput.value = '';
    if(customerNameDisplay) customerNameDisplay.textContent = '';
    if(customerIdHidden) customerIdHidden.value = '';
    updateCompleteButtonState();
    if(invoiceNumberInput) {
      fetch('/api/next-invoice-number')
        .then(res => res.json())
        .then(data => {
          console.log('Nuevo número de factura tras reset:', data.invoice_number);
          invoiceNumberInput.value = data.invoice_number || '001-001-0000001';
        });
    }
    console.log('RESET FORM ejecutado, vuelto actual:', modalChangeSpan ? modalChangeSpan.textContent : 'N/A');
    // No limpiar el vuelto aquí
  }

  // --- Aquí podrías agregar funcionalidad para cargar pedidos guardados y permitir cobrar ---

  // Ejemplo función para cargar pedido (podrías hacer fetch /sales/order/<id> y cargar saleItems)
  window.loadOrder = function(order) {
    // order = { sale_id, invoice_number, customer, items: [...] }
    saleItems.length = 0;
    order.items.forEach(i => {
      saleItems.push({
        product_id: i.product_id,
        code: i.code,
        name: i.name,
        quantity: i.quantity,
        unit_price: i.unit_price,
        subtotal: i.quantity * i.unit_price,
        iva_type: i.iva_type
      });
    });
    if(customerIdHidden) customerIdHidden.value = order.customer.id || '';
    if(customerNameDisplay) customerNameDisplay.textContent = order.customer.name || '';
    if(invoiceNumberInput) invoiceNumberInput.value = order.invoice_number || '';
    if(paymentCashInput) paymentCashInput.value = '0';
    if(paymentCardInput) paymentCardInput.value = '0';
    if(notesInput) notesInput.value = order.notes || '';
    isOrder = false; // Ahora es cobro de pedido, se usa venta
    renderProductsTable();
    updateCompleteButtonState();
  };

  // --- Inicializar ---
  function initializeSaleForm() {
    renderProductsTable();
    updateCompleteButtonState();
  }

  // --- Precarga automática de productos y cliente si vienen de un pedido ---
  if (window.prefill_items && Array.isArray(window.prefill_items) && window.prefill_items.length > 0) {
    saleItems.length = 0;
    window.prefill_items.forEach(i => {
      saleItems.push({
        product_id: i.product_id,
        code: i.code,
        name: i.name,
        quantity: i.quantity,
        unit_price: i.unit_price,
        subtotal: i.quantity * i.unit_price,
        iva_type: i.iva_type
      });
    });
    renderProductsTable();
    updateCompleteButtonState();
  }
  if (window.prefill_customer) {
    if (customerIdHidden) customerIdHidden.value = window.prefill_customer.id || '';
    if (customerNameDisplay) customerNameDisplay.textContent = window.prefill_customer.name || '';
    if (customerRucInput) customerRucInput.value = window.prefill_customer.ruc || '';
  }

  initializeSaleForm();
});
