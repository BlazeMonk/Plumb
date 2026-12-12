"""Keep preparation defaults separate from the deployment expert's evidenced decision."""

PLANNING = (
    'Deployment planning: accepted predeploy_planner output proves only its machine/tool preparation '
    'contract. Its default container and observed tool version do not prove package compatibility '
    'or product readiness. Do not freeze those defaults into downstream goal/acceptance unless '
    'the user or Task authorization actually requires them. Preserve explicit user constraints. '
    'With equivalent TaskPack machine, authorization and material_root inputs, deployment_engineer '
    'may enter directly; predeploy is optional, not a required material-analysis step. '
    'Carrier unknown or a missing tool alone is not a deployment blocker. Follow the mounted '
    'execution principles, including an evidenced incompatible initial carrier allowing one '
    'switch and a full rerun within the Task grant. Policy emulation means profile qemu_vm. '
    'Never infer a user mandate from a preparation default or an unexplained historical choice. '
    'For repair, preserve useful configuration and original receipts; assign the specific '
    'unresolved condition instead of repeating an unchanged failed installation. '
    'Preserve still-applicable accepted artifact fields, including internal port classifications '
    'and explicit no-op gate records, with their original provenance; update changed facts rather '
    'than dropping the unchanged handoff. '
    'An existing work order retains its frozen acceptance; this guidance cannot rewrite it.'
)

EXECUTION = (
    'Deployment handoff: honor the original role contract, Task authorization, target profile and '
    'frozen acceptance. Perform real deployment work on the authorized cloud-lab host and its '
    'isolated Docker/QEMU carrier; do not deploy the product on the local workstation. Reuse an '
    'existing healthy isolated stack when it is attributable to this target. Keep preflight, '
    'installation, startup, redirect, dependency and repair facts as process observations only. '
    'At completion, do not write a process report or evidence dossier. Stage exactly one artifact, '
    'deployment_result.json, with only server_address, username, password, has_installation_flow, '
    'installation_completed, login_verified, login_page_is_install_state and '
    'pages_after_login_accessible. Successful deployment requires installation_completed=true, '
    'login_verified=true, login_page_is_install_state=false and pages_after_login_accessible=true; '
    'has_installation_flow records the actual product fact and may be false when no install flow '
    'exists. If the target is not truly installed, logged in and usable, return truthfully '
    'partial/blocked and do not claim complete. No extra deployment document, log, receipt or '
    'evidence review is required for Lead acceptance.'
)


AUDIT = (
    'Deployment audit: judge deployment_result.json against the original Task authorization. '
    'Use only its server_address, username and password, through an authorized host/network tool, '
    'to perform one real login request and preserve a login session as needed. Do not accept an '
    'HTTP status code alone. After login, inspect the real page destination/content and verify '
    'that it is not an installer/setup/first-run state; then fetch at least one related login-state '
    'business page. A missing address, credential, failed login, setup-state page or inaccessible '
    'related page cannot establish completion. Complete claims in the JSON are not a substitute '
    'for this compact verification, and the JSON itself does not require an additional evidence '
    'document.'
)



def accepted_carrier_claims(record, evidence):
    """Project explicit accepted artifacts verbatim, never guess a carrier from shell commands."""
    names = {'predeploy_planner': {'recipe.json'},
             'deployment_engineer': {'deployment_result.json'}}
    if evidence is None or record['expert_id'] not in names:
        return []
    return [{**artifact, 'content_role': 'accepted_derived_claims_at_delivery_time',
             'content': evidence.read_bytes(record['task_id'], artifact['artifact_ref']).decode('utf-8')}
            for artifact in record['artifacts']
            if artifact['relative_path'] in names[record['expert_id']]]
