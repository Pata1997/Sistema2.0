document.addEventListener('DOMContentLoaded', () => {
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

  const notesInput = document.getElementById('notes');
  const submitOrderBtn = document.getElementById('submitOrder');
  const clienteOcasionalCheckbox = document.getElementById('clienteOcasional');

  if (!window.products) window.products = [];
  const orderItems = [];

  let searchTimeout;
  customerRucInput.addEventListener('input', () => {
    clearTimeout(searchTimeout);
    const searchValue = customerRucInput.value.trim().toLowerCase();
    if (searchValue.length < 3) {
      customerNameDisplay.textContent = '';
      customerIdHidden.value = '';
      return;
    }
    searchTimeout = setTimeout(() => {
      fetch(`/api/clientes?search=${encodeURIComponent(searchValue)}`)
        .then(res => {
          if (!res.ok) throw new Error('Cliente no encontrado');
          return res.json();
        })
        .then(data => {
          if (data && data.length > 0) {
            // Si hay varios resultados, muestra el primero
            customerNameDisplay.textContent = data[0].name || '';
            customerIdHidden.value = data[0].id || '';
          } else {
            customerNameDisplay.textContent = 'Cliente no encontrado';
            customerIdHidden.value = '';
          }
        })
        .catch(() => {
          customerNameDisplay.textContent = 'Cliente no encontrado';
          customerIdHidden.value = '';
        });
    }, 500);
  });

  let selectedProduct = null;

  // Autocompletado para productos
  const suggestionBox = document.createElement('div');
  suggestionBox.style.position = 'absolute';
  suggestionBox.style.zIndex = '1000';
  suggestionBox.style.background = '#fff';
  suggestionBox.style.border = '1px solid #ccc';
  suggestionBox.style.width = productSearchInput.offsetWidth + 'px';
  suggestionBox.style.maxHeight = '200px';
  suggestionBox.style.overflowY = 'auto';
  suggestionBox.style.display = 'none';
  productSearchInput.parentNode.appendChild(suggestionBox);

  productSearchInput.addEventListener('input', () => {
    selectedProduct = null;
    const search = productSearchInput.value.trim().toLowerCase();
    suggestionBox.innerHTML = '';
    if (!search) {
      suggestionBox.style.display = 'none';
      return;
    }
    const matches = window.products.filter(p =>
      p.code.toLowerCase().includes(search) || p.name.toLowerCase().includes(search)
    );
    if (matches.length === 0) {
      suggestionBox.style.display = 'none';
      return;
    }
    matches.slice(0, 10).forEach(product => {
      const item = document.createElement('div');
      item.textContent = `${product.code} - ${product.name}`;
      item.style.padding = '4px 8px';
      item.style.cursor = 'pointer';
      item.addEventListener('mousedown', () => {
        productSearchInput.value = product.code;
        selectedProduct = product;
        suggestionBox.style.display = 'none';
      });
      suggestionBox.appendChild(item);
    });
    suggestionBox.style.display = 'block';
  });

  document.addEventListener('click', (e) => {
    if (!suggestionBox.contains(e.target) && e.target !== productSearchInput) {
      suggestionBox.style.display = 'none';
    }
  });

  // Autocompletado para clientes (RUC o nombre)
  const customerSuggestionBox = document.createElement('div');
  customerSuggestionBox.style.position = 'absolute';
  customerSuggestionBox.style.zIndex = '1000';
  customerSuggestionBox.style.background = '#fff';
  customerSuggestionBox.style.border = '1px solid #ccc';
  customerSuggestionBox.style.width = customerRucInput.offsetWidth + 'px';
  customerSuggestionBox.style.maxHeight = '200px';
  customerSuggestionBox.style.overflowY = 'auto';
  customerSuggestionBox.style.display = 'none';
  customerRucInput.parentNode.appendChild(customerSuggestionBox);

  customerRucInput.addEventListener('input', () => {
    clearTimeout(searchTimeout);
    const searchValue = customerRucInput.value.trim().toLowerCase();
    customerSuggestionBox.innerHTML = '';
    if (searchValue.length < 3) {
      customerNameDisplay.textContent = '';
      customerIdHidden.value = '';
      customerSuggestionBox.style.display = 'none';
      return;
    }
    searchTimeout = setTimeout(() => {
      fetch(`/api/clientes?search=${encodeURIComponent(searchValue)}`)
        .then(res => res.json())
        .then(data => {
          if (Array.isArray(data) && data.length > 0) {
            data.slice(0, 10).forEach(cliente => {
              const item = document.createElement('div');
              item.textContent = `${cliente.ruc || ''} - ${cliente.name}`;
              item.style.padding = '4px 8px';
              item.style.cursor = 'pointer';
              item.addEventListener('mousedown', () => {
                customerRucInput.value = cliente.ruc;
                customerNameDisplay.textContent = cliente.name || '';
                customerIdHidden.value = cliente.id || '';
                customerSuggestionBox.style.display = 'none';
              });
              customerSuggestionBox.appendChild(item);
            });
            customerSuggestionBox.style.display = 'block';
          } else {
            customerNameDisplay.textContent = 'Cliente no encontrado';
            customerIdHidden.value = '';
            customerSuggestionBox.style.display = 'none';
          }
        })
        .catch(() => {
          customerNameDisplay.textContent = 'Cliente no encontrado';
          customerIdHidden.value = '';
          customerSuggestionBox.style.display = 'none';
        });
    }, 500);
  });

  document.addEventListener('click', (e) => {
    if (!customerSuggestionBox.contains(e.target) && e.target !== customerRucInput) {
      customerSuggestionBox.style.display = 'none';
    }
  });

  addProductBtn.addEventListener('click', () => {
    const search = productSearchInput.value.trim().toLowerCase();
    const quantity = parseInt(quantityInput.value);
    if (!search && !selectedProduct) return alert('Por favor, busca un producto.');
    if (quantity <= 0) return alert('La cantidad debe ser mayor que cero.');

    let product = null;
    if (selectedProduct) {
      product = selectedProduct;
    } else {
      // Buscar primero por código exacto
      product = window.products.find(p => p.code.toLowerCase() === search);
      // Si no encuentra, buscar por nombre exacto
      if (!product) {
        product = window.products.find(p => p.name.toLowerCase() === search);
      }
      // Si aún no encuentra, buscar por coincidencia parcial
      if (!product) {
        const matches = window.products.filter(p =>
          p.code.toLowerCase().includes(search) || p.name.toLowerCase().includes(search)
        );
        if (matches.length === 1) {
          product = matches[0];
        } else if (matches.length > 1) {
          alert('Hay más de un producto que coincide, selecciona de la lista.');
          return;
        }
      }
    }
    if (!product) return alert('Producto no encontrado.');
    if (product.stock_current < quantity) return alert('Stock insuficiente.');

    const existingIndex = orderItems.findIndex(i => i.product_id === product.id);
    if (existingIndex >= 0) {
      orderItems[existingIndex].quantity += quantity;
      orderItems[existingIndex].subtotal = orderItems[existingIndex].quantity * orderItems[existingIndex].unit_price;
    } else {
      orderItems.push({
        product_id: product.id,
        code: product.code,
        name: product.name,
        quantity: quantity,
        unit_price: parseFloat(product.sale_price),
        subtotal: quantity * parseFloat(product.sale_price),
        iva_type: product.iva_type
      });
    }

    productSearchInput.value = '';
    quantityInput.value = 1;
    renderProductsTable();
    selectedProduct = null;
  });

  // Permitir agregar producto con Enter en el campo cantidad o producto
  productSearchInput.addEventListener('keydown', function(e) {
    if (e.key === 'Enter') {
      e.preventDefault();
      addProductBtn.click();
    }
  });
  quantityInput.addEventListener('keydown', function(e) {
    if (e.key === 'Enter') {
      e.preventDefault();
      addProductBtn.click();
    }
  });

  function renderProductsTable() {
    productsTableBody.innerHTML = '';
    if (orderItems.length === 0) {
      emptyProductsDiv.style.display = 'block';
      updateTotals();
      return;
    }
    emptyProductsDiv.style.display = 'none';

    orderItems.forEach((item, index) => {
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
        orderItems.splice(idx, 1);
        renderProductsTable();
      });
    });

    updateTotals();
  }

  function updateTotals() {
    let subtotal = 0, iva5 = 0, iva10 = 0;

    orderItems.forEach(item => {
      subtotal += item.subtotal;
      if (item.iva_type === '5') iva5 += item.subtotal / 21;
      else if (item.iva_type === '10') iva10 += item.subtotal / 11;
    });

    subtotalDisplay.textContent = formatCurrency(subtotal);
    iva5Display.textContent = formatCurrency(Math.round(iva5));
    iva10Display.textContent = formatCurrency(Math.round(iva10));
    totalDisplay.textContent = formatCurrency(subtotal);
  }

  function formatCurrency(value) {
    return `₲ ${value.toLocaleString('es-PY', { minimumFractionDigits: 0 })}`;
  }

  submitOrderBtn.addEventListener('click', () => {
    if (orderItems.length === 0) return alert('Agrega productos al pedido.');

    const data = {
      customer_id: clienteOcasionalCheckbox && clienteOcasionalCheckbox.checked ? null : (customerIdHidden.value || null),
      clienteOcasional: clienteOcasionalCheckbox && clienteOcasionalCheckbox.checked ? true : false,
      notes: notesInput.value,
      items: orderItems.map(i => ({
        product_id: i.product_id,
        quantity: i.quantity,
        unit_price: i.unit_price,
        iva_type: i.iva_type
      }))
    };

    fetch('/orders/new', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    })
    .then(res => res.json())
    .then(resp => {
      if (resp.success) {
        alert('Pedido registrado con éxito');
        location.href = '/orders/new';
      } else {
        alert('Error: ' + (resp.error || 'desconocido'));
      }
    })
    .catch(err => {
      alert('Error al enviar el pedido.');
      console.error(err);
    });
  });
});
