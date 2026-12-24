from fastapi import APIRouter

from app.api.deps import not_implemented

router = APIRouter()


@router.get("/projects/{project_id}/environments")
async def list_environments(project_id: str):
    not_implemented("list environments")


@router.post("/projects/{project_id}/environments")
async def create_environment(project_id: str):
    not_implemented("create environment")


@router.patch("/environments/{environment_id}")
async def update_environment(environment_id: str):
    not_implemented("update environment")


@router.delete("/environments/{environment_id}")
async def delete_environment(environment_id: str):
    not_implemented("delete environment")


@router.get("/projects/{project_id}/variables")
async def list_variables(project_id: str):
    not_implemented("list variables")


@router.post("/projects/{project_id}/variables")
async def create_variable(project_id: str):
    not_implemented("create variable")


@router.patch("/variables/{variable_id}")
async def update_variable(variable_id: str):
    not_implemented("update variable")


@router.delete("/variables/{variable_id}")
async def delete_variable(variable_id: str):
    not_implemented("delete variable")


@router.get("/projects/{project_id}/api-definitions")
async def list_api_definitions(project_id: str):
    not_implemented("list api definitions")


@router.post("/projects/{project_id}/api-definitions")
async def create_api_definition(project_id: str):
    not_implemented("create api definition")


@router.get("/api-definitions/{api_definition_id}")
async def get_api_definition(api_definition_id: str):
    not_implemented("get api definition")


@router.patch("/api-definitions/{api_definition_id}")
async def update_api_definition(api_definition_id: str):
    not_implemented("update api definition")


@router.delete("/api-definitions/{api_definition_id}")
async def delete_api_definition(api_definition_id: str):
    not_implemented("delete api definition")


@router.post("/projects/{project_id}/openapi/import")
async def import_openapi(project_id: str):
    not_implemented("import openapi")


@router.get("/projects/{project_id}/ui-elements")
async def list_ui_elements(project_id: str):
    not_implemented("list ui elements")


@router.post("/projects/{project_id}/ui-elements")
async def create_ui_element(project_id: str):
    not_implemented("create ui element")


@router.get("/ui-elements/{element_id}")
async def get_ui_element(element_id: str):
    not_implemented("get ui element")


@router.patch("/ui-elements/{element_id}")
async def update_ui_element(element_id: str):
    not_implemented("update ui element")


@router.delete("/ui-elements/{element_id}")
async def delete_ui_element(element_id: str):
    not_implemented("delete ui element")


@router.get("/ui-elements/{element_id}/versions")
async def list_ui_element_versions(element_id: str):
    not_implemented("list ui element versions")
