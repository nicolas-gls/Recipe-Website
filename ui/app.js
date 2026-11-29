const config = window.APP_CONFIG || {};
const catalogUrl = (config.catalogUrl || "").replace(/\/$/, "");
const shoppingUrl = (config.shoppingUrl || "").replace(/\/$/, "");
const CLIENT_ID_KEY = "shopping_client_id";

function getClientId() {
  let clientId = localStorage.getItem(CLIENT_ID_KEY);
  if (!clientId) {
    clientId = crypto.randomUUID();
    localStorage.setItem(CLIENT_ID_KEY, clientId);
  }
  return clientId;
}

function shoppingHeaders(json = false) {
  const headers = { "X-Client-ID": getClientId() };
  if (json) headers["Content-Type"] = "application/json";
  return headers;
}

function updateCartCount(count = 0) {
  document.querySelectorAll("#cart-count").forEach((element) => { element.textContent = count ? `(${count})` : ""; });
}

async function refreshCartCount() {
  try {
    const state = await requestJson(`${shoppingUrl}/shopping-list`, { headers: shoppingHeaders() });
    updateCartCount(state.entries.length);
  } catch (_error) { updateCartCount(0); }
}

function escapeHtml(value) {
  return String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#039;");
}

function formatAmount(value) {
  const number = Number(value);
  return Number.isInteger(number) ? String(number) : number.toFixed(2).replace(/0+$/, "").replace(/\.$/, "");
}

function formatUnit(unit) {
  return ["qty", "qty.", "count", "pcs", "piece", "pieces"].includes(String(unit || "").toLowerCase()) ? "" : unit || "";
}

function imageUrl(imagePath) {
  if (!imagePath) return "";
  if (/^https?:\/\//i.test(imagePath)) return imagePath;
  return `${catalogUrl}/${String(imagePath).replace(/^\//, "")}`;
}

function showMessage(elementId, message, kind = "error") {
  const element = document.getElementById(elementId);
  if (!element) return;
  element.className = `message ${kind}`;
  element.textContent = message;
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, options);
  let body = null;
  try { body = await response.json(); } catch (_error) { /* status is still useful */ }
  if (!response.ok) {
    if (response.status === 503) {
      throw new Error("Service is starting up, please wait a moment and try again.");
    }
    throw new Error(body?.detail || `Request failed with status ${response.status}.`);
  }
  return body;
}

async function addRecipe(recipeId, servings) {
  const amount = Number.parseInt(servings, 10);
  if (!Number.isInteger(amount) || amount <= 0) return;
  try {
    await requestJson(`${shoppingUrl}/shopping-list/entries`, { method: "POST", headers: shoppingHeaders(true), body: JSON.stringify({ recipe_id: recipeId, target_servings: amount }) });
    await refreshCartCount();
    showMessage(document.getElementById("catalog-message") ? "catalog-message" : "recipe-message", "Recipe added to your shopping list.", "success");
  } catch (error) { showMessage(document.getElementById("catalog-message") ? "catalog-message" : "recipe-message", `Shopping list could not be updated: ${error.message}`); }
}

async function loadCatalog() {
  const searchForm = document.getElementById("search-form");
  const searchInput = document.getElementById("search-input");
  const grid = document.getElementById("recipe-grid");

  async function render() {
    const query = searchInput.value.trim();
    const url = `${catalogUrl}/recipes${query ? `?q=${encodeURIComponent(query)}` : ""}`;
    try {
      const recipes = await requestJson(url);
      grid.innerHTML = recipes.length ? recipes.map((recipe) => `
        <article class="recipe-card"><img class="recipe-image" src="${escapeHtml(imageUrl(recipe.image_url))}" alt="${escapeHtml(recipe.name)}" />
          <div class="card-content"><h2>${escapeHtml(recipe.name)}</h2><p>${escapeHtml(recipe.description || "Delicious homemade recipe.")}</p>
            <div class="recipe-meta"><span>${recipe.prep_time + recipe.cook_time} mins</span><span>${escapeHtml(recipe.difficulty)}</span><span>${recipe.servings} servings</span></div>
            <div class="card-actions"><a class="btn-secondary" href="recipe.html?id=${recipe.id}">View recipe</a><input class="servings-input" type="number" min="1" max="50" value="${recipe.servings}" aria-label="Servings for ${escapeHtml(recipe.name)}" /><button class="btn add-button" data-recipe-id="${recipe.id}">Add</button></div>
          </div>
        </article>`).join("") : "<p>No recipes found.</p>";
      grid.querySelectorAll(".add-button").forEach((button) => button.addEventListener("click", () => addRecipe(Number(button.dataset.recipeId), button.previousElementSibling.value)));
    } catch (error) { showMessage("catalog-message", `Catalog is unavailable: ${error.message}`); }
  }

  searchForm.addEventListener("submit", (event) => { event.preventDefault(); render(); });
  render();
}

async function loadRecipe() {
  const params = new URLSearchParams(window.location.search);
  const recipeId = params.get("id");
  const target = document.getElementById("recipe-detail");
  if (!recipeId) { showMessage("recipe-message", "No recipe was selected."); return; }
  try {
    const servings = params.get("servings");
    const suffix = servings ? `?servings=${encodeURIComponent(servings)}` : "";
    const recipe = await requestJson(`${catalogUrl}/recipes/${encodeURIComponent(recipeId)}${suffix}`);
    target.innerHTML = `<div class="detail-grid"><div><h1>${escapeHtml(recipe.name)}</h1><p class="lead">${escapeHtml(recipe.description || "")}</p><div class="recipe-meta"><span>Prep: ${recipe.prep_time} mins</span><span>Cook: ${recipe.cook_time} mins</span><span>${escapeHtml(recipe.difficulty)}</span></div><label for="detail-servings"><strong>Servings:</strong></label> <input id="detail-servings" class="servings-input" type="number" min="1" max="50" value="${recipe.servings}" /> <button id="scale-recipe" class="btn-secondary">Scale recipe</button> <button id="detail-add" class="btn">Add to shopping list</button> <button id="edit-recipe-toggle" class="btn-secondary" type="button">Edit recipe</button></div><img class="detail-image" src="${escapeHtml(imageUrl(recipe.image_url))}" alt="${escapeHtml(recipe.name)}" /></div><div class="detail-sections"><section><h2>Ingredients</h2><ul class="ingredient-list">${recipe.ingredients.map((ingredient) => `<li>${formatAmount(ingredient.amount)} ${escapeHtml(formatUnit(ingredient.unit))} <strong>${escapeHtml(ingredient.name)}</strong></li>`).join("")}</ul></section><section><h2>Instructions</h2><ol>${recipe.steps.map((step) => `<li>${escapeHtml(step)}</li>`).join("")}</ol></section></div><section id="recipe-editor" class="recipe-editor" hidden><h2>Edit recipe</h2><form id="recipe-edit-form"><label for="edit-name">Recipe name</label><input id="edit-name" class="search-input" required maxlength="255" value="${escapeHtml(recipe.name)}" /><label for="edit-image">Replace image</label><input id="edit-image" type="file" accept="image/jpeg,image/png,image/webp" /><div id="ingredient-editor"></div><div class="ingredient-search"><label for="ingredient-search-input">Add an ingredient</label><input id="ingredient-search-input" class="search-input" placeholder="Search ingredients by name or category" /><div id="ingredient-search-results" class="ingredient-search-results"></div></div><div id="steps-editor"></div><button id="add-step" class="btn-secondary" type="button">Add instruction step</button><button class="btn" type="submit">Save recipe changes</button></form></section>`;
    renderIngredientEditor(recipe.ingredients);
    renderStepsEditor(recipe.steps);
    loadIngredientOptions();
    document.getElementById("detail-add").addEventListener("click", () => addRecipe(Number(recipe.id), document.getElementById("detail-servings").value));
    document.getElementById("scale-recipe").addEventListener("click", () => { window.location.href = `recipe.html?id=${recipe.id}&servings=${document.getElementById("detail-servings").value}`; });
    document.getElementById("edit-recipe-toggle").addEventListener("click", () => {
      const editor = document.getElementById("recipe-editor");
      const isHidden = editor.hasAttribute("hidden");
      editor.toggleAttribute("hidden", !isHidden);
      document.getElementById("edit-recipe-toggle").textContent = isHidden ? "Cancel editing" : "Edit recipe";
      if (isHidden) document.getElementById("edit-name").focus();
    });
    document.getElementById("recipe-edit-form").addEventListener("submit", (event) => saveRecipeEdits(event, recipe.id));
    document.getElementById("add-step").addEventListener("click", () => addStepEditorRow(""));
    document.getElementById("ingredient-search-input").addEventListener("input", () => loadIngredientOptions(document.getElementById("ingredient-search-input").value));
  } catch (error) { showMessage("recipe-message", `Recipe could not be loaded: ${error.message}`); }
}

function renderIngredientEditor(ingredients) {
  const target = document.getElementById("ingredient-editor");
  target.innerHTML = `<h3>Ingredients</h3><div class="ingredient-editor-list">${ingredients.map((ingredient, index) => `<div class="ingredient-editor-row" data-ingredient-id="${ingredient.id}"><span><strong>${escapeHtml(ingredient.name)}</strong><small>${escapeHtml(ingredient.category || "")}</small></span><label>Amount <input class="servings-input edit-amount" type="number" min="0.01" step="0.01" value="${ingredient.amount}" required /></label><label>Unit <input class="edit-unit" maxlength="100" value="${escapeHtml(ingredient.unit)}" required /></label><button class="link-button remove-ingredient" type="button" data-index="${index}">Remove</button></div>`).join("")}</div>`;
  target.querySelectorAll(".remove-ingredient").forEach((button) => button.addEventListener("click", () => { button.closest(".ingredient-editor-row").remove(); }));
}

function renderStepsEditor(steps) {
  const target = document.getElementById("steps-editor");
  target.innerHTML = `<h3>Instructions</h3><div class="steps-editor-list">${steps.map((step) => `<div class="step-editor-row"><span class="step-number"></span><textarea class="edit-step" rows="2" required>${escapeHtml(step)}</textarea><button class="link-button remove-step" type="button">Remove</button></div>`).join("")}</div>`;
  target.querySelectorAll(".remove-step").forEach((button) => button.addEventListener("click", () => { button.closest(".step-editor-row").remove(); renumberSteps(); }));
  renumberSteps();
}

function addStepEditorRow(value) {
  const list = document.querySelector(".steps-editor-list");
  const row = document.createElement("div");
  row.className = "step-editor-row";
  row.innerHTML = `<span class="step-number"></span><textarea class="edit-step" rows="2" required>${escapeHtml(value)}</textarea><button class="link-button remove-step" type="button">Remove</button>`;
  row.querySelector(".remove-step").addEventListener("click", () => { row.remove(); renumberSteps(); });
  list.appendChild(row);
  renumberSteps();
  row.querySelector(".edit-step").focus();
}

function renumberSteps() {
  document.querySelectorAll(".step-number").forEach((element, index) => { element.textContent = `${index + 1}.`; });
}

async function loadIngredientOptions(query = "") {
  const target = document.getElementById("ingredient-search-results");
  if (!target) return;
  try {
    const ingredients = await requestJson(`${catalogUrl}/ingredients${query.trim() ? `?q=${encodeURIComponent(query.trim())}` : ""}`);
    target.innerHTML = ingredients.map((ingredient) => `<button type="button" class="ingredient-option" data-id="${ingredient.id}"><strong>${escapeHtml(ingredient.name)}</strong> <small>${escapeHtml(ingredient.category || "")}</small></button>`).join("") || "<small>No ingredients found.</small>";
    target.querySelectorAll(".ingredient-option").forEach((button) => button.addEventListener("click", () => addIngredientToEditor(Number(button.dataset.id), button.querySelector("strong").textContent, button.querySelector("small").textContent)));
  } catch (error) { target.textContent = `Ingredient search unavailable: ${error.message}`; }
}

function addIngredientToEditor(id, name, category) {
  const target = document.getElementById("ingredient-editor");
  if (target.querySelector(`[data-ingredient-id="${id}"]`)) return;
  const list = target.querySelector(".ingredient-editor-list");
  const row = document.createElement("div");
  row.className = "ingredient-editor-row";
  row.dataset.ingredientId = id;
  row.innerHTML = `<span><strong>${escapeHtml(name)}</strong><small>${escapeHtml(category || "")}</small></span><label>Amount <input class="servings-input edit-amount" type="number" min="0.01" step="0.01" value="1" required /></label><label>Unit <input class="edit-unit" maxlength="100" value="qty" required /></label><button class="link-button remove-ingredient" type="button">Remove</button>`;
  row.querySelector(".remove-ingredient").addEventListener("click", () => row.remove());
  list.appendChild(row);
}

async function saveRecipeEdits(event, recipeId) {
  event.preventDefault();
  const rows = [...document.querySelectorAll(".ingredient-editor-row")];
  const payload = { name: document.getElementById("edit-name").value, ingredients: rows.map((row) => ({ ingredient_id: Number(row.dataset.ingredientId), amount: Number(row.querySelector(".edit-amount").value), unit: row.querySelector(".edit-unit").value })), steps: [...document.querySelectorAll(".edit-step")].map((step) => step.value) };
  try {
    await requestJson(`${catalogUrl}/recipes/${encodeURIComponent(recipeId)}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    const image = document.getElementById("edit-image").files[0];
    if (image) { const form = new FormData(); form.append("image", image); await requestJson(`${catalogUrl}/recipes/${encodeURIComponent(recipeId)}/image`, { method: "POST", body: form }); }
    showMessage("recipe-message", "Recipe changes saved.", "success");
    await loadRecipe();
  } catch (error) { showMessage("recipe-message", `Recipe could not be saved: ${error.message}`); }
}

async function renderSelectedRecipes(entries) {
  const target = document.getElementById("selected-recipes");
  if (!entries.length) { target.innerHTML = '<p>Your shopping list is empty. <a href="index.html">Browse the catalog</a> to add recipes.</p>'; return; }

  const namedCart = await Promise.all(entries.map(async (item) => {
    try {
      const recipe = await requestJson(`${catalogUrl}/recipes/${encodeURIComponent(item.recipe_id)}`);
      return { ...item, name: recipe.name };
    } catch (_error) {
      return { ...item, name: `Recipe #${item.recipe_id}` };
    }
  }));

  target.innerHTML = `<h2>Selected recipes</h2><div class="selected-list">${namedCart.map((item) => `<div class="selected-item"><span>${escapeHtml(item.name)}</span><label>Servings <input class="servings-input selected-servings" data-id="${item.recipe_id}" type="number" min="1" max="50" value="${item.target_servings}" /></label><button class="link-button remove-recipe" data-id="${item.recipe_id}">Remove</button></div>`).join("")}</div><button id="refresh-shopping" class="btn">Update shopping list</button>`;
  target.querySelectorAll(".remove-recipe").forEach((button) => button.addEventListener("click", async () => { try { await requestJson(`${shoppingUrl}/shopping-list/entries/${button.dataset.id}`, { method: "DELETE", headers: shoppingHeaders() }); await loadShoppingPage(); } catch (error) { showMessage("shopping-message", `Recipe could not be removed: ${error.message}`); } }));
  document.getElementById("refresh-shopping").addEventListener("click", async () => { try { await Promise.all([...target.querySelectorAll(".selected-servings")].map((input) => requestJson(`${shoppingUrl}/shopping-list/entries/${input.dataset.id}`, { method: "PATCH", headers: shoppingHeaders(true), body: JSON.stringify({ target_servings: Number(input.value) }) }))); await loadShoppingPage(); } catch (error) { showMessage("shopping-message", `Shopping list could not be updated: ${error.message}`); } });
}

async function loadShoppingResults() {
  const target = document.getElementById("shopping-results");
  try {
    const result = await requestJson(`${shoppingUrl}/shopping-list/calculate`, { method: "POST", headers: shoppingHeaders() });
    target.innerHTML = `<h2>Required supermarket products</h2><div class="table-wrapper"><table><thead><tr><th>Category</th><th>Ingredient</th><th>Needed</th><th>Product</th><th>Packages</th><th>Estimated cost</th></tr></thead><tbody>${result.items.map((item) => `<tr><td>${escapeHtml(item.category || "General")}</td><td><strong>${escapeHtml(item.ingredient_name)}</strong></td><td>${formatAmount(item.total_amount)} ${escapeHtml(formatUnit(item.unit))}</td><td>${escapeHtml(item.suggested_product_name || "N/A")}</td><td>${item.packages_needed}</td><td>€${Number(item.estimated_price).toFixed(2)}</td></tr>`).join("")}</tbody></table></div><p class="total-box">Total estimated cost: <strong>€${Number(result.total_estimated_cost).toFixed(2)}</strong></p>`;
  } catch (error) { showMessage("shopping-message", `Shopping service is unavailable: ${error.message}`); }
}

async function loadShoppingPage() {
  try {
    const state = await requestJson(`${shoppingUrl}/shopping-list`, { headers: shoppingHeaders() });
    updateCartCount(state.entries.length);
    await renderSelectedRecipes(state.entries);
    await loadShoppingResults();
  } catch (error) { showMessage("shopping-message", `Shopping service is unavailable: ${error.message}`); }
}

document.addEventListener("DOMContentLoaded", () => {
  updateCartCount();
  const page = document.body.dataset.page;
  if (page === "catalog") loadCatalog();
  if (page === "recipe") loadRecipe();
  if (page === "shopping") loadShoppingPage();
  if (page !== "shopping") refreshCartCount();
});
