const walletSlider = document.getElementById("walletSlider");
const walletDisplay = document.getElementById("walletDisplay");
const dietaryFilter = document.getElementById("dietaryFilter");
const categoryFilter = document.getElementById("categoryFilter");
const sortFilter = document.getElementById("sortFilter");
const oneLiteToggle = document.getElementById("oneLiteToggle");
const xrayToggle = document.getElementById("xrayToggle");
const resultsGrid = document.getElementById("resultsGrid");

const statEligible = document.getElementById("statEligible");
const statTraps = document.getElementById("statTraps");
const statScanned = document.getElementById("statScanned");

const trapCardToggle = document.getElementById("trapCardToggle");
const trapsDrawer = document.getElementById("trapsDrawer");
const trapsList = document.getElementById("trapsList");

const checkoutModal = document.getElementById("checkoutModal");
const modalBody = document.getElementById("modalBody");
const closeModalBtn = document.getElementById("closeModalBtn");

const conciergeForm = document.getElementById("conciergeForm");
const conciergeInput = document.getElementById("conciergeInput");

let latestRecommendations = [];
let latestWalletCap = 160;

function updateMcpBadge(dataSource) {
  const pill = document.getElementById("mcp-live-pill");
  const dot = document.getElementById("mcp-live-dot");
  const text = document.getElementById("mcp-live-text");
  if (!pill) return;

  if (dataSource === "swiggy_mcp_live") {
    pill.style.background = "#dcfce7";
    pill.style.color = "#166534";
    dot.style.background = "#16a34a";
    text.textContent = "LIVE SWIGGY MCP • mcp.swiggy.com/food";
  } else {
    pill.style.background = "#fef3c7";
    pill.style.color = "#92400e";
    dot.style.background = "#d97706";
    text.textContent = "Calibrated Campus Snapshot";
  }
}

async function fetchDiscover() {
  latestWalletCap = parseFloat(walletSlider.value);
  const payload = {
    wallet_cap_inr: latestWalletCap,
    dietary: dietaryFilter.value,
    meal_type: categoryFilter.value,
    max_distance_km: 4.5,
    has_swiggy_one_lite: oneLiteToggle.checked,
    sort_by: sortFilter.value,
  };

  const res = await fetch("/api/discover", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  renderDashboard(data);
}

function renderDashboard(data) {
  updateMcpBadge(data.data_source);
  latestRecommendations = data.recommendations;
  statEligible.textContent = data.eligible_count;
  statTraps.textContent = data.hidden_fee_traps_filtered_out;
  statScanned.textContent = data.total_items_scanned;

  // Render Blocked Traps Drawer
  if (data.blocked_traps && data.blocked_traps.length) {
    trapsList.innerHTML = data.blocked_traps
      .map(
        (t) => `
        <div class="trap-item-card">
          <div><strong>${t.item_name}</strong> (${t.restaurant_name})</div>
          <div class="trap-prices">Menu ₹${t.base_price.toFixed(0)} → Checkout ₹${t.true_total.toFixed(0)} (+₹${t.hidden_markup_inr.toFixed(0)} hidden fees)</div>
          <div style="color:#686b78;">${t.reason} • Exceeds cap by ₹${t.over_budget_by_inr.toFixed(0)}</div>
        </div>`
      )
      .join("");
  } else {
    trapsList.innerHTML = `<div class="trap-item-card">No hidden fee traps blocked at this budget cap!</div>`;
  }

  const showXray = xrayToggle.checked;

  if (!data.recommendations.length) {
    resultsGrid.innerHTML = `<p style="grid-column: 1/-1; text-align:center; padding: 32px; color: #686b78;">
      No meals fit under ₹${data.wallet_cap_inr} with current filters. Try sliding your UPI cap up by ₹15–₹20!
    </p>`;
    return;
  }

  resultsGrid.innerHTML = data.recommendations
    .map((rec, idx) => {
      const { item, breakdown, unit_economics, value_score, combo_unlock } = rec;
      const effectiveTotal = combo_unlock ? combo_unlock.new_true_total : breakdown.true_total;
      const effectiveHeadroom = (data.wallet_cap_inr - effectiveTotal).toFixed(0);

      const comboHtml = combo_unlock
        ? `<div class="combo-box">
            <div class="combo-title">⚡ Combo Arbitrage Unlock (Save ₹${combo_unlock.net_savings_vs_solo.toFixed(0)})</div>
            <div>Solo bill is ₹${breakdown.true_total.toFixed(0)} (over cap), but adding <b>${combo_unlock.addon_item_name} (₹${combo_unlock.addon_price})</b> triggers <b>${combo_unlock.unlocked_benefit}</b> → drops True Total to <b>₹${combo_unlock.new_true_total.toFixed(0)}</b>!</div>
          </div>`
        : "";

      const couponHtml = breakdown.coupon_code
        ? `<div class="receipt-row discount-row">
            <span>Coupon (${breakdown.coupon_code})</span>
            <span>-₹${breakdown.coupon_discount.toFixed(2)}</span>
          </div>`
        : "";

      return `
        <article class="meal-card">
          <div>
            <div class="card-top">
              <div>
                <div class="dish-title">
                  <span class="veg-dot ${item.is_veg ? "veg" : "non-veg"}"></span>
                  ${item.item_name}
                </div>
                <div class="rest-meta">
                  ${item.restaurant_name} • ${item.distance_km} km • ⭐ ${item.rating} • Satiety ${item.satiety_score}/10
                </div>
              </div>
            </div>

            <div class="price-banner">
              <div>
                <div class="true-price">₹${effectiveTotal.toFixed(0)} <span style="font-size:0.78rem;font-weight:600;">All-In</span></div>
                <div class="base-strike">Menu Base: ₹${item.base_price.toFixed(0)} • Score: ${value_score}/100</div>
              </div>
              <div class="headroom-badge">₹${effectiveHeadroom} left in UPI</div>
            </div>

            ${comboHtml}
          </div>

          <div>
            <div class="receipt-table">
              <div class="receipt-row"><span>Item Base</span><span>₹${breakdown.base_price.toFixed(2)}</span></div>
              <div class="receipt-row"><span>Restaurant Packaging</span><span>₹${breakdown.packaging_charge.toFixed(2)}</span></div>
              <div class="receipt-row"><span>Delivery (${item.distance_km} km)</span><span>₹${breakdown.delivery_fee.toFixed(2)}</span></div>
              <div class="receipt-row"><span>Platform Fee + GST</span><span>₹${(breakdown.platform_fee + breakdown.gst_amount).toFixed(2)}</span></div>
              ${couponHtml}
            </div>

            <div class="xray-box ${showXray ? "" : "hidden"}">
              <div class="xray-header">Swiggy Unit Economics X-Ray</div>
              <div class="receipt-row"><span>Commission (${(item.commission_pct * 100).toFixed(0)}%) + Fees</span><span>₹${(unit_economics.commission_revenue + unit_economics.customer_fee_revenue).toFixed(2)}</span></div>
              <div class="receipt-row"><span>Est. Rider Payout + Coupon Share</span><span>-₹${(unit_economics.estimated_rider_payout + unit_economics.swiggy_coupon_share).toFixed(2)}</span></div>
              <div class="receipt-row"><span>Net Contribution Margin</span><span class="margin-pos">+₹${unit_economics.net_contribution_margin.toFixed(2)}</span></div>
            </div>

            <button class="btn-order" onclick="triggerMcpCheckout(${idx})">
              Lock ₹${effectiveTotal.toFixed(0)} via Swiggy MCP →
            </button>
          </div>
        </article>
      `;
    })
    .join("");
}

async function triggerMcpCheckout(idx) {
  const rec = latestRecommendations[idx];
  if (!rec) return;

  const { item, breakdown, combo_unlock } = rec;
  const finalTotal = combo_unlock ? combo_unlock.new_true_total : breakdown.true_total;

  const res = await fetch("/api/mcp-checkout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      item_id: item.item_id,
      item_name: item.item_name,
      restaurant_name: item.restaurant_name,
      true_total: finalTotal,
      wallet_cap_inr: latestWalletCap,
      coupon_code: combo_unlock ? "CAMPUS40" : breakdown.coupon_code,
      addon_item_name: combo_unlock ? combo_unlock.addon_item_name : null,
    }),
  });
  const data = await res.json();

  modalBody.innerHTML = `
    <p style="font-size:0.85rem;color:#686b78;margin-bottom:12px;">
      Order Token: <strong>${data.order_token}</strong>
    </p>
    ${data.mcp_trace
      .map(
        (s) => `
      <div class="trace-step">
        <div class="trace-tool">[Step ${s.step}] ${s.tool} — ${s.status}</div>
        <div style="color:#475569;margin-top:2px;">${s.detail}</div>
      </div>`
      )
      .join("")}
    <div class="upi-confirm-box">
      <div style="font-size:1.15rem;font-weight:800;">Guaranteed UPI Charge: ₹${data.guaranteed_upi_payable.toFixed(2)}</div>
      <div style="font-size:0.82rem;margin-top:4px;">Zero checkout surprise • ₹${data.headroom_saved.toFixed(2)} remaining in student wallet</div>
    </div>
  `;
  checkoutModal.classList.remove("hidden");
}

trapCardToggle.addEventListener("click", () => {
  trapsDrawer.classList.toggle("hidden");
});

closeModalBtn.addEventListener("click", () => {
  checkoutModal.classList.add("hidden");
});

checkoutModal.addEventListener("click", (e) => {
  if (e.target === checkoutModal) checkoutModal.classList.add("hidden");
});

walletSlider.addEventListener("input", () => {
  walletDisplay.textContent = `₹${walletSlider.value}`;
  fetchDiscover();
});

[dietaryFilter, categoryFilter, sortFilter, oneLiteToggle].forEach((el) =>
  el.addEventListener("change", fetchDiscover)
);

xrayToggle.addEventListener("change", fetchDiscover);

conciergeForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const prompt = conciergeInput.value.trim();
  if (!prompt) return;

  const currentCap = parseFloat(walletSlider.value);

  const res = await fetch("/api/concierge", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      prompt,
      current_wallet_cap: currentCap,
      has_swiggy_one_lite: oneLiteToggle.checked,
    }),
  });
  const data = await res.json();
  latestWalletCap = data.parsed_filters.wallet_cap_inr;
  walletSlider.value = latestWalletCap;
  walletDisplay.textContent = `₹${latestWalletCap}`;
  dietaryFilter.value = data.parsed_filters.dietary;
  categoryFilter.value = data.parsed_filters.meal_type;
  renderDashboard(data.results);
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    conciergeInput.value = chip.dataset.prompt;
    conciergeForm.dispatchEvent(new Event("submit"));
  });
});

fetchDiscover();