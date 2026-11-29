# Recipe Hub

A recipe catalog and shopping-list web app built as two FastAPI services with
SQL Server databases and a static HTML/CSS/JavaScript UI. Browse and search
recipes, scale ingredient quantities by servings, and combine ingredients from
multiple recipes into a shopping list with estimated package-based prices.

## Features

- Browse recipes and search by recipe name or ingredient.
- View recipe details and adjust ingredient quantities for a target serving size.
- Add recipes to a shopping list and combine shared ingredients across selected
  recipes.
- Persist the selected shopping-list recipes and serving counts in the Shopping
  SQL Server database, scoped to a generated browser client ID.
- Estimate costs using whole supermarket packages and the lowest-priced product
  option available for each ingredient.
- Edit an existing recipe's name, ingredient amounts, ingredient selection, and
  image from the recipe detail page, and add, remove, or edit ordered
  instructions. Ingredient choices can be listed or searched by name/category
  before they are added.

On a recipe detail page, select **Edit recipe** to open the editing form. The
form supports changing the name, replacing the image, changing ingredient
amounts and units, removing existing ingredients, and adding new ingredients
from the searchable database-backed ingredient list. It also supports editing
existing instruction steps, adding new steps, and removing steps.

The app does not currently track ingredients users already have at home or
provide a workflow for creating new recipes. Editing existing recipes is
supported by the Catalog service.

## Requirements

- Docker Desktop with Compose
- Python 3.10 or newer for running the service tests and validation tools

The Catalog and Shopping services each have their own dependency manifests in
`services/catalog/` and `services/shopping/`. The normal local workflow uses
Docker Compose, which builds the service images from those manifests.

## Run the split application with Docker Compose

The Assignment 2 stack runs SQL Server, an idempotent database-initialization
service, the Catalog service, the Shopping service, and the static UI served by
Nginx. The UI is not a third application service; it is the same static content
that is uploaded to Azure Storage static website hosting for the deployed
environment.

Create local-only database credentials from the example file:

```bash
cp .env.example .env
```

Do not commit `.env`. On Apple Silicon, enable Rosetta emulation in Docker
Desktop because the SQL Server image is published for `linux/amd64`.

Start the complete stack:

```bash
docker compose up --build
```

The local endpoints are:

- UI: <http://localhost:8080>
- Catalog API: <http://localhost:8001>
- Shopping API: <http://localhost:8002>
- Catalog health: <http://localhost:8001/health>
- Shopping health: <http://localhost:8002/health>

The deployed UI is available at
<https://ndgrassieu2024ui.z28.web.core.windows.net/>.

The `init-db` Compose service creates `catalog_db`, `shopping_db`, and their
separate logins by running `db/init.sql`. The script is idempotent. The
application services then run their own versioned migrations. SQL Server data
is kept in the `mssql-data` Docker volume, so restarting the stack does not
reseed or recreate the databases.

To test the cross-service failure behavior, stop Catalog while the rest of the
stack is running:

```bash
docker compose stop catalog
```

Shopping continues to serve its own `/health` endpoint, while a shopping-list
request returns a controlled service-unavailable response because its Catalog
HTTP call cannot complete. Restart Catalog with:

```bash
docker compose start catalog
```

Stop the stack when finished:

```bash
docker compose down
```

## Run one backend service without the UI

Use the same SQL Server and initialization services, but start only the
backend services needed for the flow you want to test. First create `.env` as
described above. Catalog can run by itself:

```bash
docker compose up --build mssql init-db catalog
```

Catalog is available at <http://localhost:8001>, including its `/docs` and
`/health` endpoints. Shopping's main shopping-list flow requires Catalog over
HTTP, so running Shopping for a useful end-to-end check starts Catalog as its
dependency but still omits the UI:

```bash
docker compose up --build mssql init-db catalog shopping
```

Shopping is then available at <http://localhost:8002>. Stop these services with
`docker compose down` when finished. To run the Python application directly
instead of in its container, use the service Dockerfile as the reference for
its working directory, environment variables, and port; it must still have a
reachable SQL Server and, for Shopping's cross-service flow, a reachable
Catalog URL.

## Assignment 2 service tests

The Assignment 2 coverage and test results come only from the new split-service
tests. They are kept with their respective services:

- `services/catalog/tests/` tests the Catalog service logic.
- `services/shopping/tests/test_services.py` tests Shopping service logic.
- `services/shopping/tests/test_cross_seam_integration.py` tests Shopping calling
  Catalog over HTTP.

Run the split-service tests with:

```bash
DATABASE_URL='mssql+pymssql://test:test@localhost:1433/catalog_db' \
PYTHONPATH=services/catalog \
python -m pytest -q services/catalog/tests \
  --cov=app.catalog.services \
  --cov-report=term-missing \
  --cov-fail-under=70

DATABASE_URL='mssql+pymssql://test:test@localhost:1433/shopping_db' \
CATALOG_URL='http://127.0.0.1:9' \
PYTHONPATH=services/shopping \
python -m pytest -q services/shopping/tests \
  --cov=app.shopping.services \
  --cov-report=term-missing \
  --cov-fail-under=70
```

Catalog tests include recipe name validation, missing-recipe handling,
ingredient search, atomic ingredient/name/instruction updates, blank-step
validation, and image upload type/signature validation. The UI JavaScript is
also checked with `node --check ui/app.js`; the full browser editing flow can
be verified by opening a recipe, selecting **Edit recipe**, changing its
instructions, and refreshing after saving.

The service tests replace database connections with deterministic fakes. The
cross-seam integration test starts a local HTTP Catalog stub and verifies that
Shopping calls it over HTTP before using Shopping's own product database. It
does not require Azure or a live SQL Server.

Latest verified local results are 18 Catalog tests passed with 84.21% coverage
and 17 Shopping tests passed with 88.62% coverage. These results include the
Catalog recipe write paths, Shopping persistence CRUD, migration idempotency,
transaction rollback, UI/API contract checks, and the cross-seam Catalog HTTP
flow.

To manually verify persisted Shopping state with Compose, use any UUID as a
temporary browser client ID:

```bash
CLIENT_ID='11111111-1111-1111-1111-111111111111'
curl -H "X-Client-ID: $CLIENT_ID" http://localhost:8002/shopping-list
curl -X POST http://localhost:8002/shopping-list/entries \
  -H "X-Client-ID: $CLIENT_ID" \
  -H 'Content-Type: application/json' \
  -d '{"recipe_id":1,"target_servings":2}'
curl -X PATCH http://localhost:8002/shopping-list/entries/1 \
  -H "X-Client-ID: $CLIENT_ID" \
  -H 'Content-Type: application/json' \
  -d '{"target_servings":4}'
curl -X POST http://localhost:8002/shopping-list/calculate \
  -H "X-Client-ID: $CLIENT_ID"
curl -X DELETE http://localhost:8002/shopping-list/entries/1 \
  -H "X-Client-ID: $CLIENT_ID"
```

The UI performs the same operations automatically. Open
<http://localhost:8080/shopping.html>, add recipes from the Catalog, change
servings, remove a recipe, reload the page, and confirm the persisted state is
restored.

## API

The service-specific FastAPI documentation at `/docs` describes the request and
response models. The primary endpoints are:

| Method | Endpoint                   | Purpose                                                  |
| ------ | -------------------------- | -------------------------------------------------------- |
| `GET`  | `/recipes`                 | List recipes; optionally filter with `?q=search-term`.   |
| `GET`  | `/recipes/{recipe_id}`     | Get recipe details; optionally scale with `?servings=4`. |
| `GET`  | `/ingredients`             | List/search ingredient options for recipe editing.       |
| `PUT`  | `/recipes/{recipe_id}`     | Update name, instructions, and ingredient selection.   |
| `POST` | `/recipes/{recipe_id}/image` | Upload a validated JPEG, PNG, or WebP image.          |
| `GET`  | `/shopping-list`            | Read the persisted list for `X-Client-ID`.               |
| `POST` | `/shopping-list/entries`    | Add a recipe to the persisted list.                     |
| `PATCH`| `/shopping-list/entries/{recipe_id}` | Update saved servings.                         |
| `DELETE`| `/shopping-list/entries/{recipe_id}` | Remove a saved recipe.                        |
| `POST` | `/shopping-list/calculate`  | Calculate products from persisted entries.              |
| `GET`  | `/health`                  | Check application and database health.                   |

Example persisted Shopping-list flow:

```json
{
  "recipe_id": 1,
  "target_servings": 4
}
```

Send that body to `POST /shopping-list/entries` with an `X-Client-ID` header,
then call `POST /shopping-list/calculate` with the same header. Shopping loads
the saved entries and calls Catalog for the recipe data used in the calculation.
If a saved recipe ID no longer exists in Catalog, calculation returns HTTP 404
with a controlled error instead of silently returning an empty list. Catalog
unavailability remains a controlled HTTP 503/504/502 response according to the
failure type.

## Data model

Catalog owns recipes, ingredients, and the `recipe_ingredients` relationship in
its SQL Server database. Shopping owns supermarket products, pricing, and
`shopping_list_entries` in its own SQL Server database. A shopping entry stores
the Catalog `recipe_id` as an application-level reference; there is no
cross-database foreign key. Shopping requests recipe data from Catalog over
HTTP and never reads the Catalog database directly. Versioned migrations and
seed data are committed under each service's `migrations/` directory, with
`003_add_shopping_list_entries.sql` adding the persisted list table.

The application has no authentication or user accounts. The static UI creates
one UUID client ID with `crypto.randomUUID()` and stores only that identifier
in localStorage as `shopping_client_id`. It sends the identifier in the
`X-Client-ID` header to Shopping. The database-backed API is the source of
truth for selected recipes and servings; localStorage is not used to store the
shopping list itself. This is browser/session-specific rather than secure
user-specific persistence: clearing browser storage loses access to the list,
and anyone who obtains the client ID could access it.

## Historical Assignment 1 artifacts and ADRs

`ADR.md` records decisions made throughout the assignment. ADR-7 was written
when the original monolithic application, its SQLite source database, and the
migration generator were still present. The repository has since removed the
monolith from the active application, but the original JSON/CSV source data and
`scripts/generate_migration_sql.py` are retained as historical artifacts for
grading and reproducibility. The current services do not depend on them: their
committed SQL migrations are the source of truth for local and Azure database
initialization. To review ADR-7 in its original context, check the repository
state at the time that ADR was written.

Several ADR entries intentionally describe files that have since changed or
been removed. ADRs 1–5 are the unchanged Assignment 1 record: they describe
the original single-process FastAPI application, SQLite database, Jinja2
templates, shared tables, and root tests. They remain historical decisions and
are not a description of the current runtime. ADR-6 documents the split into
Catalog and Shopping and mentions that the monolith was temporarily retained
while the migration was completed; the old root application has now been
removed. ADR-7 refers to `data/app.db` and the one-off migration generator. The
source database is no longer present, the original JSON/CSV source data is
retained for grading, and the generator is retained as a historical artifact;
the committed service migrations are now authoritative. ADR-9 refers to the
old root `tests/` directory as temporary; those tests were removed with the
monolith, while the current tests live under each service. The root
`requirements.txt`, server-rendered templates, and the old root `app/static/`
assets were also removed because each service now owns its dependencies and the
UI is static in `ui/`. The Catalog service's current recipe images remain under
`services/catalog/app/static/uploads/`. These changes are visible in the
repository history at the time each ADR was written.

### ADR changes for persisted Shopping state

`ADR.md` entries 1-5 remain unchanged. ADR-6 already assigns
shopping-list generation and pricing to Shopping, and ADR-7 already assigns
Shopping its own database and requires application-level references across the
service boundary. The 2026/11/28 and 2026/11/29 ADR updates extend that decision by adding
`shopping_list_entries` through migration 003, so Shopping now persists the
selected recipe IDs and serving counts in its existing database. The calculated
supermarket product list remains derived data and is still built using Catalog
HTTP calls. This preserves the two-service, two-database architecture required
by Assignment 2 without introducing a third service, shared database, or
authentication system.

The older Assignment 2 ADR entries were edited because implementation continued
after their original decisions were recorded. The later Shopping persistence,
recipe editing, testing, and deployment-verification changes needed to be added
to the relevant existing decisions so the ADR history describes the final
system accurately. The original decision dates remain visible, while the later
update dates identify when those additions were documented.

The remaining Assignment 2 free choices are recorded in ADR-8 and ADR-9.
Azure CLI was selected over Bicep or Terraform because this assignment has a
small fixed Azure resource contract and the workflow needs direct commands for
revision health gates, traffic switching, secrets, and generated UI
configuration. GHCR was selected because the Assignment 2 instructions name it
as the free default registry; Azure Container Registry would add a fixed
monthly cost that is not justified for this Azure for Students deployment.
The pinned runtime dependencies remain below the assignment's approximate
twelve-package soft cap: Catalog has five runtime packages and Shopping has
four. Pytest, coverage, linting, and security tools are development/CI
dependencies rather than production image dependencies.

## Assignment 1 feedback addressed

The Assignment 1 feedback identified three Catalog issues: whitespace-only
recipe names could be saved, renaming a missing recipe redirected with HTTP
303 instead of returning an error, and the image-upload route accepted arbitrary
files. Those mutation routes belonged to the removed monolithic application.

The active Assignment 2 Catalog service now supports editing existing recipes.
Names are trimmed and whitespace-only names are rejected; missing recipe edits
return HTTP 404; and image uploads require JPEG, PNG, or WebP content with a
matching signature and a 5 MB limit. Ingredient relationship changes are
written atomically, so adding/removing ingredients and changing amounts are
saved together with the ordered instruction steps. Blank instruction steps are
rejected. Regression tests cover the write path, whitespace rejection,
missing-resource behavior, duplicate ingredients, blank steps, and image
signatures.

The Shopping persistence change is separate from the original Catalog feedback:
it addresses an Assignment 2 domain-persistence gap rather than changing the
Assignment 1 recipe feedback. Shopping now owns persisted list selections in
its existing database, while Catalog remains the owner of recipe and ingredient
data.

## OpenAPI and CI

The service contracts are committed as generated OpenAPI 3.1 documents:

- `services/catalog/openapi.yaml`
- `services/shopping/openapi.yaml`

The root `system.yaml` describes the UI, service paths, environment variables,
cross-service call, and Azure resources. It is validated against
`system.schema.json` together with both OpenAPI documents.

Generate the service documents locally with:

```bash
DATABASE_URL='mssql+pymssql://user:pass@localhost:1433/catalog_db' \
  PYTHONPATH=services/catalog python scripts/generate_openapi.py catalog
DATABASE_URL='mssql+pymssql://user:pass@localhost:1433/shopping_db' \
  PYTHONPATH=services/shopping python scripts/generate_openapi.py shopping
```

The GitHub Actions workflow in `.github/workflows/ci.yml` runs on pushes and
pull requests. It lints Python sources, validates the generated specifications,
starts an ephemeral SQL Server container and runs migration/health smoke
checks, runs both service suites with separate 70% coverage gates, and builds
both Docker images. It also runs `pip-audit` against the pinned dependency
manifests for software composition analysis (SCA) and Bandit against the
Python source tree for static application security testing (SAST). Pushes to
`main` run through this reusable CI workflow before the CD workflow can deploy.
The CD workflow uses Azure CLI rather than a separate IaC state tool, and it
deploys SHA-tagged public GHCR images because those choices satisfy the
assignment's free-resource and reproducibility requirements.

Run the security checks locally with:

```bash
pip-audit \
  -r services/catalog/requirements.txt \
  -r services/shopping/requirements.txt
bandit -r services scripts -x '*/tests/*' -ll -ii
```

## Azure infrastructure setup

Azure resources must be created in the Azure for Students subscription and in
one of that subscription's allowed regions. The current subscription policy
allows `switzerlandnorth`, `swedencentral`, `germanywestcentral`,
`francecentral`, and `italynorth`. The selected region is `francecentral`, the
closest allowed region to Spain and therefore the expected lowest-latency option
for this deployment. Use it consistently.

The Azure CLI on macOS can be selected explicitly with:

```bash
export PATH="/opt/homebrew/bin:$PATH"
az version
```

### Set local deployment variables

Replace `YOUR_AZURE_SUBSCRIPTION_ID` locally with the subscription ID shown by
`az account list`; do not commit the real value:

```bash
export AZ_SUBSCRIPTION_ID="YOUR_AZURE_SUBSCRIPTION_ID"
export AZ_REGION="francecentral"
export AZ_PREFIX="ndgrass-ieu2024"
export AZ_RESOURCE_GROUP="rg-ndgrass-ieu2024"
export AZ_STORAGE_ACCOUNT="ndgrassieu2024ui"
export AZ_SQL_SERVER="ndgrass-ieu2024-sql"
export AZ_CONTAINER_ENV="ndgrass-ieu2024-env"
export AZ_IDENTITY="ndgrass-ieu2024-github"
export AZ_CATALOG_DATABASE="ndgrass-ieu2024-catalog-db"
export AZ_SHOPPING_DATABASE="ndgrass-ieu2024-shopping-db"
export AZ_CATALOG_APP="ndgrass-ieu2024-catalog"
export AZ_SHOPPING_APP="ndgrass-ieu2024-shopping"
export UI_ORIGIN="https://ndgrassieu2024ui.z28.web.core.windows.net"
```

### Sign in and select the subscription

```bash
az login --use-device-code
az account list -o table
az account set --subscription "$AZ_SUBSCRIPTION_ID"
az account show -o table
```

### Confirm the allowed region

```bash
az account list-locations --query "[].{name:name,displayName:displayName}" -o table
az policy assignment list \
  --scope "/subscriptions/$AZ_SUBSCRIPTION_ID" \
  --query "[].{name:displayName,scope:scope,parameters:parameters}" -o json
```

### Register providers and create the resource group

```bash
az account set --subscription "$AZ_SUBSCRIPTION_ID"
az provider register --namespace Microsoft.App
az provider register --namespace Microsoft.OperationalInsights
az provider register --namespace Microsoft.Sql
az provider register --namespace Microsoft.Storage
az provider register --namespace Microsoft.ManagedIdentity
```

Create the assignment resource group:

```bash
az group create --name "$AZ_RESOURCE_GROUP" --location "$AZ_REGION"
```

Create the StorageV2 account for the static UI and enable static website
hosting:

```bash
az storage account create \
  --name "$AZ_STORAGE_ACCOUNT" \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --location "$AZ_REGION" \
  --sku Standard_LRS \
  --kind StorageV2 \
  --https-only true \
  --min-tls-version TLS1_2
az storage blob service-properties update \
  --account-name "$AZ_STORAGE_ACCOUNT" \
  --auth-mode login \
  --static-website \
  --index-document index.html \
  --404-document index.html
az storage account show \
  --name "$AZ_STORAGE_ACCOUNT" \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --query "{name:name,location:primaryLocation,webEndpoint:primaryEndpoints.web}" \
  -o table
```

The SQL server creation command is documented separately because its
administrator password must be supplied interactively and must never be written
to this repository. Run these commands one at a time in your own terminal.

1. Start a hidden password prompt:

```zsh
read -r -s "SQL_ADMIN_PASSWORD?SQL administrator password: "
```

2. When the prompt appears, type your SQL administrator password and press
   **Enter**. Nothing will appear while you type. Do not add a trailing `\` to
   the command. Do not send this password in chat or put it in a file. Azure requires a strong password; do not use
   `sqladmin` or the server name inside it.

3. Move to a new terminal line:

```bash
echo
```

4. Create the logical SQL server. This command reads the password from the
   temporary shell variable; it does not print the password:

```bash
az sql server create --name "$AZ_SQL_SERVER" --resource-group "$AZ_RESOURCE_GROUP" --location "$AZ_REGION" --admin-user sqladmin --admin-password "$SQL_ADMIN_PASSWORD"
```

5. Remove the password from the current shell after the command succeeds:

```bash
unset SQL_ADMIN_PASSWORD
```

Create the two serverless General Purpose Gen5 databases on the logical server.
The Azure SQL free offer allows the free limit on one database per subscription;
the second database remains serverless with the same 0.5-1 vCore bounds and
locally redundant backups:

```bash
az sql db create \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --server "$AZ_SQL_SERVER" \
  --name "${AZ_PREFIX}-catalog-db" \
  --edition GeneralPurpose \
  --family Gen5 \
  --capacity 1 \
  --compute-model Serverless \
  --min-capacity 0.5 \
  --auto-pause-delay 60 \
  --backup-storage-redundancy Local \
  --max-size 32GB \
  --use-free-limit \
  --free-limit-exhaustion-behavior AutoPause
az sql db create \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --server "$AZ_SQL_SERVER" \
  --name "${AZ_PREFIX}-shopping-db" \
  --edition GeneralPurpose \
  --family Gen5 \
  --capacity 1 \
  --compute-model Serverless \
  --min-capacity 0.5 \
  --auto-pause-delay 60 \
  --backup-storage-redundancy Local \
  --max-size 32GB
```

Allow Azure services to reach the SQL server. Add a temporary personal IP
firewall rule only when administering the database, then remove it afterwards:

```bash
az sql server firewall-rule create \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --server "$AZ_SQL_SERVER" \
  --name AllowAzureServices \
  --start-ip-address 0.0.0.0 \
  --end-ip-address 0.0.0.0
```

For local SQL administration, temporarily allow your current public IP and
remove this rule immediately after creating the service logins:

```zsh
export AZ_ADMIN_IP="$(curl -s https://api.ipify.org)"
az sql server firewall-rule create \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --server "$AZ_SQL_SERVER" \
  --name TemporaryAdminIP \
  --start-ip-address "$AZ_ADMIN_IP" \
  --end-ip-address "$AZ_ADMIN_IP"
```

Create one SQL login per service. Use the hidden prompts below and do not send
any of these passwords in chat. Avoid apostrophes in the two service passwords
because they are inserted into SQL string literals:

```zsh
read -r -s "SQL_ADMIN_PASSWORD?SQL administrator password: "
echo
read -r -s "CATALOG_DB_PASSWORD?Catalog database password: "
echo
read -r -s "SHOPPING_DB_PASSWORD?Shopping database password: "
echo
```

Create the two server-level logins while connected to `master`. The database
users are created in separate connections because Azure SQL Database does not
support switching databases with `USE` in one connection:

```zsh
cat <<'SQL' | docker run --platform linux/amd64 --rm -i \
  --entrypoint /opt/mssql-tools18/bin/sqlcmd \
  mcr.microsoft.com/mssql/server:2022-latest \
  -S "${AZ_SQL_SERVER}.database.windows.net" \
  -d master \
  -U sqladmin \
  -P "$SQL_ADMIN_PASSWORD" \
  -C -b \
  -v CATALOG_DB_PASSWORD="$CATALOG_DB_PASSWORD" \
     SHOPPING_DB_PASSWORD="$SHOPPING_DB_PASSWORD" \
  -i /dev/stdin
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'catalog_user')
BEGIN
    CREATE LOGIN [catalog_user] WITH PASSWORD = '$(CATALOG_DB_PASSWORD)';
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'shopping_user')
BEGIN
    CREATE LOGIN [shopping_user] WITH PASSWORD = '$(SHOPPING_DB_PASSWORD)';
END
GO
SQL
```

Create the Catalog database user with a new connection:

```zsh
cat <<'SQL' | docker run --platform linux/amd64 --rm -i \
  --entrypoint /opt/mssql-tools18/bin/sqlcmd \
  mcr.microsoft.com/mssql/server:2022-latest \
  -S "${AZ_SQL_SERVER}.database.windows.net" \
  -d "ndgrass-ieu2024-catalog-db" \
  -U sqladmin \
  -P "$SQL_ADMIN_PASSWORD" \
  -C -b \
  -i /dev/stdin
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'catalog_user')
    CREATE USER [catalog_user] FOR LOGIN [catalog_user];
IF IS_ROLEMEMBER(N'db_datareader', N'catalog_user') <> 1 ALTER ROLE db_datareader ADD MEMBER [catalog_user];
IF IS_ROLEMEMBER(N'db_datawriter', N'catalog_user') <> 1 ALTER ROLE db_datawriter ADD MEMBER [catalog_user];
IF IS_ROLEMEMBER(N'db_ddladmin', N'catalog_user') <> 1 ALTER ROLE db_ddladmin ADD MEMBER [catalog_user];
GO
SQL
```

Create the Shopping database user with a new connection:

```zsh
cat <<'SQL' | docker run --platform linux/amd64 --rm -i \
  --entrypoint /opt/mssql-tools18/bin/sqlcmd \
  mcr.microsoft.com/mssql/server:2022-latest \
  -S "${AZ_SQL_SERVER}.database.windows.net" \
  -d "ndgrass-ieu2024-shopping-db" \
  -U sqladmin \
  -P "$SQL_ADMIN_PASSWORD" \
  -C -b \
  -i /dev/stdin
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'shopping_user')
    CREATE USER [shopping_user] FOR LOGIN [shopping_user];
IF IS_ROLEMEMBER(N'db_datareader', N'shopping_user') <> 1 ALTER ROLE db_datareader ADD MEMBER [shopping_user];
IF IS_ROLEMEMBER(N'db_datawriter', N'shopping_user') <> 1 ALTER ROLE db_datawriter ADD MEMBER [shopping_user];
IF IS_ROLEMEMBER(N'db_ddladmin', N'shopping_user') <> 1 ALTER ROLE db_ddladmin ADD MEMBER [shopping_user];
GO
SQL
```

Delete the temporary firewall rule after all three commands succeed:

```zsh
az sql server firewall-rule delete \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --server "$AZ_SQL_SERVER" \
  --name TemporaryAdminIP
```

Then clear the password variables:

```zsh
unset SQL_ADMIN_PASSWORD CATALOG_DB_PASSWORD SHOPPING_DB_PASSWORD AZ_ADMIN_IP
```

Create the Consumption-plan Container Apps environment. Azure creates the
associated Log Analytics workspace as part of this operation. Workload Profiles
mode is required because the deployment uses multiple revisions and explicit
traffic switching:

```bash
az containerapp env create \
  --name "$AZ_CONTAINER_ENV" \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --location "$AZ_REGION" \
  --enable-workload-profiles true
```

Create the user-assigned managed identity used by GitHub Actions, grant it
Contributor only on this resource group, and trust only the `main` branch of
this repository through OpenID Connect:

```bash
az identity create \
  --name "$AZ_IDENTITY" \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --location "$AZ_REGION"
AZ_IDENTITY_CLIENT_ID="$(az identity show --name "$AZ_IDENTITY" --resource-group "$AZ_RESOURCE_GROUP" --query clientId -o tsv)"
AZ_IDENTITY_PRINCIPAL_ID="$(az identity show --name "$AZ_IDENTITY" --resource-group "$AZ_RESOURCE_GROUP" --query principalId -o tsv)"
az role assignment create \
  --assignee-object-id "$AZ_IDENTITY_PRINCIPAL_ID" \
  --assignee-principal-type ServicePrincipal \
  --role Contributor \
  --scope "/subscriptions/$AZ_SUBSCRIPTION_ID/resourceGroups/$AZ_RESOURCE_GROUP"
az identity federated-credential create \
  --name github-main-oidc \
  --identity-name "$AZ_IDENTITY" \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --issuer https://token.actions.githubusercontent.com \
  --subject repo:nicolas-gls@115884118/Recipe-Website@1379363739:ref:refs/heads/main \
  --audiences api://AzureADTokenExchange
```

### GitHub Actions deployment secrets

The CD workflow uses GitHub OIDC and does not store an Azure password. Add
these repository secrets after authenticating the GitHub CLI. The commands pipe
values directly into GitHub and do not place them in the repository:

```zsh
gh auth login
az identity show \
  --name "$AZ_IDENTITY" \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --query clientId -o tsv | gh secret set AZURE_CLIENT_ID --repo nicolas-gls/Recipe-Website
az account show --query tenantId -o tsv | gh secret set AZURE_TENANT_ID --repo nicolas-gls/Recipe-Website
printf '%s' "$AZ_SUBSCRIPTION_ID" | gh secret set AZURE_SUBSCRIPTION_ID --repo nicolas-gls/Recipe-Website
```

After creating the `catalog_user` and `shopping_user` logins, enter those same
service passwords again through hidden prompts and store them as repository
secrets:

```zsh
read -r -s "CATALOG_DB_PASSWORD?Catalog database password: "
echo
printf '%s' "$CATALOG_DB_PASSWORD" | gh secret set CATALOG_DB_PASSWORD --repo nicolas-gls/Recipe-Website
unset CATALOG_DB_PASSWORD
read -r -s "SHOPPING_DB_PASSWORD?Shopping database password: "
echo
printf '%s' "$SHOPPING_DB_PASSWORD" | gh secret set SHOPPING_DB_PASSWORD --repo nicolas-gls/Recipe-Website
unset SHOPPING_DB_PASSWORD
```

The CD workflow in `.github/workflows/cd.yml` builds SHA-tagged `linux/amd64`
images, pushes them to GHCR, signs in to Azure through OIDC, deploys each
Container Apps revision with database URLs stored as Container Apps secrets,
probes the revision health endpoints, switches 100% traffic only after a
successful probe, generates `ui/config.js`, uploads the static UI, and runs
post-deployment health checks. It then runs
`scripts/verify_azure_deployment.sh`, which checks the public ingress and
replica bounds of both Container Apps, `/health`, UI-origin CORS preflight,
and the exact serverless SQL configuration of both databases: General Purpose,
Gen5, 0.5-1 vCores, 60-minute auto-pause, and 32 GB maximum size. GHCR
packages must be public so Azure can pull the images without storing registry
credentials in Container Apps.

After the initial Azure setup, pipeline deployments are performed through
GitHub Actions using the configured Azure managed identity and OIDC. The
initial Azure infrastructure setup, together with some verification and
configuration operations, was performed manually or by other Azure identities.
This distinction matters when interpreting Azure Activity Log evidence: it can
attribute later resource changes to the GitHub identity, but it cannot prove
that every historical Azure or data-plane operation was made by GitHub Actions.

### Verify the deployed Azure configuration

After authenticating with Azure and exporting the variables from the setup
sections above, run the same verification script used by CD:

```bash
az login --use-device-code
bash scripts/verify_azure_deployment.sh
```

The script does not read or print database connection strings, passwords,
subscription IDs, tenant IDs, or storage keys.

To verify the deployed persisted Shopping state without exposing secrets, obtain
the public Shopping hostname and use a temporary UUID client ID:

```bash
SHOPPING_FQDN="$(az containerapp show \
  --name "$AZ_SHOPPING_APP" \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --query properties.configuration.ingress.fqdn --output tsv)"
CLIENT_ID='11111111-1111-1111-1111-111111111111'
curl -H "X-Client-ID: $CLIENT_ID" "https://$SHOPPING_FQDN/shopping-list"
curl -X POST "https://$SHOPPING_FQDN/shopping-list/entries" \
  -H "X-Client-ID: $CLIENT_ID" \
  -H 'Content-Type: application/json' \
  -d '{"recipe_id":1,"target_servings":2}'
curl -X PATCH "https://$SHOPPING_FQDN/shopping-list/entries/1" \
  -H "X-Client-ID: $CLIENT_ID" \
  -H 'Content-Type: application/json' \
  -d '{"target_servings":4}'
curl -X POST "https://$SHOPPING_FQDN/shopping-list/calculate" \
  -H "X-Client-ID: $CLIENT_ID"
curl -X DELETE "https://$SHOPPING_FQDN/shopping-list/entries/1" \
  -H "X-Client-ID: $CLIENT_ID"
```

The Shopping startup logs should show migration
`003_add_shopping_list_entries.sql`, and the database migration history should
contain that version exactly once. Use a temporary client ID and delete the
test entry after verification.

### Capture SQL pause/resume evidence

SQL pause/resume is a manual operational test because the serverless free offer
uses Azure's configured auto-pause interval. Do not change the free-offer
settings just to shorten the test. First record the deployed database
configuration and current status without exposing credentials:

```bash
for db in "${AZ_PREFIX}-catalog-db" "${AZ_PREFIX}-shopping-db"; do
  az sql db show \
    --resource-group "$AZ_RESOURCE_GROUP" \
    --server "$AZ_SQL_SERVER" \
    --name "$db" \
    --query '{name:name,status:status,computeModel:properties.computeModel,minCapacity:properties.minCapacity}' \
    --output table
done
```

Leave the application idle until both databases report a paused state. Poll
without printing any connection information:

```bash
while true; do
  for db in "${AZ_PREFIX}-catalog-db" "${AZ_PREFIX}-shopping-db"; do
    az sql db show \
      --resource-group "$AZ_RESOURCE_GROUP" \
      --server "$AZ_SQL_SERVER" \
      --name "$db" \
      --query '{name:name,status:status}' \
      --output table
  done
  sleep 60
done
```

After a paused state is observed, record the first request and the recovery
request. The first request may return a designed cold-start 503; the retry
should return 200 after the Container App and SQL database resume:

```bash
CATALOG_URL="$(az containerapp show \
  --name "$AZ_PREFIX-catalog" \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --query properties.configuration.ingress.fqdn --output tsv)"

date -u
curl --silent --show-error --output /tmp/catalog-health-first.json \
  --write-out 'first_request_status=%{http_code} duration_seconds=%{time_total}\n' \
  "https://$CATALOG_URL/health" || true

curl --fail --silent --show-error --retry 18 --retry-delay 10 --retry-all-errors \
  --write-out 'recovery_status=%{http_code} duration_seconds=%{time_total}\n' \
  "https://$CATALOG_URL/health"
```

Save the status/timing output and the corresponding Container Apps startup log
for the report:

```bash
az containerapp logs show \
  --name "$AZ_PREFIX-catalog" \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --type system \
  --tail 100
```

Repeat the health and log commands for Shopping if both databases were paused.

## Evidence

Evidence is stored under `evidence/` and is kept separate from application
code and secrets. The current evidence file is
`evidence/azure/migration-evidence.md`. It records the Azure deployment
revision, successful Catalog and Shopping startup logs, the migration history
from each `schema_migrations` table, post-migration row counts, and
representative rows showing that existing data remained present after
`002_add_is_active.sql`. The same file now also records the final deployment's
Shopping `003_add_shopping_list_entries.sql` startup log and secret-safe live
CRUD checks proving that the persisted-list table exists and supports adding,
reading, updating, duplicate rejection, and deleting entries. It also records
the before/after comparison: the pre-migration state from the preserved
migration-data snapshot and the post-migration state queried from the live
Azure databases.

The migration recovery demonstration is recorded in
`evidence/azure/migration-recovery.md`. It documents a disposable SQL Server
test in which a transactional migration failed, rolled back without changing
the data or migration history, and was then corrected with a new forward
migration. It records the successful recovery checks and explains that an
Azure backup restore was not performed because no live Azure data was damaged.

The partial-failure test is recorded in `evidence/local/partial-failure.md`.
It shows Catalog being stopped while Shopping remains healthy, followed by a
`POST /shopping-list/calculate` request with an `X-Client-ID` returning HTTP
503 with the controlled message `Catalog service is currently unavailable.`
Catalog was then restarted and Shopping health recovered successfully.

CI/CD evidence is recorded in `evidence/ci-cd/pipeline-evidence.md`. It links
the final successful CD run for commit `4b504202cc3490fb90cb398f64d498c9b0490984`,
the failed CD run, the revision health-check fix, and the earlier successful
deployment used for historical migration evidence. It also explains the
earlier OIDC subject mismatch and the express/legacy Container Apps environment
problem, including why those setup incidents do not have separate GitHub run
URLs.

The evidence file contains no passwords, connection strings, subscription or
tenant identifiers, tokens, or storage keys. When new evidence is captured,
add it under `evidence/` with a descriptive filename and update this README's
Evidence section to identify the file and summarize what it proves. Evidence
should state whether it was collected from the live Azure deployment, a local
reproduction, or both.

The submission report is `Assignment 2 Report.pdf`. The report diagrams are
stored in `report-diagrams/` and are generated from the deployed architecture
and committed service migrations:

- `report-diagrams/deployment-diagram.png`
- `report-diagrams/catalog-database-diagram.png`
- `report-diagrams/shopping-database-diagram.png`

## Project layout

```text
Recipe-Website/
├── .dockerignore
├── .env.example
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── cd.yml
├── ADR.md
├── AI_USAGE.md
├── README.md
├── Assignment 2 Report.pdf
├── assignment_1.md
├── daily_plan_assignment_2.txt
├── docker-compose.yml
├── data/                         # retained Assignment 1 source artifacts
│   ├── recipes.json
│   └── supermarket_products.csv
├── evidence/
│   ├── azure/
│   │   ├── migration-evidence.md
│   │   └── migration-recovery.md
│   ├── local/
│   │   └── partial-failure.md
│   └── ci-cd/
│       └── pipeline-evidence.md
├── report-diagrams/
│   ├── deployment-diagram.png
│   ├── catalog-database-diagram.png
│   └── shopping-database-diagram.png
├── db/
│   └── init.sql
├── scripts/
│   ├── generate_migration_sql.py # historical Assignment 1 migration tool
│   ├── generate_openapi.py
│   ├── validate_specs.py
│   └── verify_azure_deployment.sh
├── system.yaml
├── system.schema.json
├── services/
│   ├── catalog/
│   │   ├── Dockerfile
│   │   ├── app/
│   │   │   └── static/uploads/   # Catalog recipe images
│   │   ├── migrations/
│   │   ├── openapi.yaml
│   │   ├── requirements-dev.txt
│   │   ├── requirements.txt
│   │   └── tests/
│   └── shopping/
│       ├── Dockerfile
│       ├── app/
│       ├── migrations/            # includes 003_add_shopping_list_entries.sql
│       ├── openapi.yaml
│       ├── requirements-dev.txt
│       ├── requirements.txt
│       └── tests/
└── ui/
    ├── index.html
    ├── recipe.html
    ├── shopping.html
    ├── app.js
    ├── config.js
    └── styles.css
```

The assignment instruction PDFs and the Assignment 1 report are also retained
at the repository root as documentation. The Assignment 2 report is retained
as `Assignment 2 Report.pdf`, with its supporting diagrams under
`report-diagrams/`. The old monolithic runtime files,
root tests, SQLite database, and root dependency manifest are not part of the
active project layout.
