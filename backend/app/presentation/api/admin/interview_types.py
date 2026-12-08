"""Admin interview types and report stage types (ADR-0029): admin only
(``AdminUserDp``, 403 ADM-1001), not gated. Rows are addressed by key.

* ``/admin/interview-types``: list, create (key from ``name_en``, 409
  ADM-1019), rename and remap (``PATCH``), reorder (``PUT /order``),
  archive and restore (409 ADM-1021 on ``unknown``), delete an unused one
  (409 ADM-1020, ADM-1021).
* ``/admin/report-stage-types``: the same, plus the suggested topics (422
  ADM-1023 past 12); archive is 409 ADM-1022 while an interview type
  pre-fills the stage type.

An unknown or archived report stage type chosen for an interview type, or
an unknown key in an order, is 422 EVT-1014; an unknown key in the path is
404 GEN-1001.
"""

from fastapi import APIRouter, Response

from app.application.dto.interview_type import (
    InterviewTypeCreateDTO,
    InterviewTypeUpdateDTO,
    ReportStageTypeCreateDTO,
    ReportStageTypeUpdateDTO,
)
from app.application.use_cases.admin.interview_types.archive import (
    SetInterviewTypeArchivedUseCase,
)
from app.application.use_cases.admin.interview_types.create import (
    CreateInterviewTypeUseCase,
)
from app.application.use_cases.admin.interview_types.delete import (
    DeleteInterviewTypeUseCase,
)
from app.application.use_cases.admin.interview_types.list import (
    ListAdminInterviewTypesUseCase,
)
from app.application.use_cases.admin.interview_types.reorder import (
    ReorderInterviewTypesUseCase,
)
from app.application.use_cases.admin.interview_types.update import (
    UpdateInterviewTypeUseCase,
)
from app.application.use_cases.admin.report_stage_types.archive import (
    SetReportStageTypeArchivedUseCase,
)
from app.application.use_cases.admin.report_stage_types.create import (
    CreateReportStageTypeUseCase,
)
from app.application.use_cases.admin.report_stage_types.delete import (
    DeleteReportStageTypeUseCase,
)
from app.application.use_cases.admin.report_stage_types.list import (
    ListAdminReportStageTypesUseCase,
)
from app.application.use_cases.admin.report_stage_types.reorder import (
    ReorderReportStageTypesUseCase,
)
from app.application.use_cases.admin.report_stage_types.update import (
    UpdateReportStageTypeUseCase,
)
from app.presentation.dependencies import (
    AdminUserDp,
    InterviewTypeRepositoryDp,
    ReportStageTypeRepositoryDp,
)
from app.presentation.schemas import DetailSchema
from app.presentation.schemas.interview_type import (
    AdminInterviewTypeOut,
    AdminReportStageTypeOut,
    InterviewTypeCreate,
    InterviewTypeUpdate,
    ReportStageTypeCreate,
    ReportStageTypeUpdate,
    StageTopic,
    TypeOrder,
)

router = APIRouter(
    prefix='/admin',
    tags=['Admin - Interview types'],
    responses={'403': {'model': DetailSchema}},
)


def _topics(topics: list[StageTopic]) -> list[tuple[str, str]]:
    return [(topic.label_en, topic.label_pt_br) for topic in topics]


def _type_out(dto) -> AdminInterviewTypeOut:
    return AdminInterviewTypeOut.model_validate(dto.model_dump())


def _stage_out(dto) -> AdminReportStageTypeOut:
    return AdminReportStageTypeOut.model_validate(dto.model_dump())


# --- interview types ------------------------------------------------------


@router.get('/interview-types', response_model=list[AdminInterviewTypeOut])
async def list_admin_interview_types(
    admin: AdminUserDp, repo: InterviewTypeRepositoryDp
):
    rows = await ListAdminInterviewTypesUseCase(repo).execute()
    return [_type_out(row) for row in rows]


@router.post(
    '/interview-types',
    response_model=AdminInterviewTypeOut,
    status_code=201,
)
async def create_interview_type(
    body: InterviewTypeCreate,
    admin: AdminUserDp,
    repo: InterviewTypeRepositoryDp,
    stage_repo: ReportStageTypeRepositoryDp,
):
    dto = await CreateInterviewTypeUseCase(repo, stage_repo).execute(
        InterviewTypeCreateDTO(**body.model_dump()), admin.id
    )
    return _type_out(dto)


@router.put('/interview-types/order', status_code=204)
async def reorder_interview_types(
    body: TypeOrder, admin: AdminUserDp, repo: InterviewTypeRepositoryDp
):
    await ReorderInterviewTypesUseCase(repo).execute(body.keys, admin.id)
    return Response(status_code=204)


@router.patch('/interview-types/{key}', response_model=AdminInterviewTypeOut)
async def update_interview_type(
    key: str,
    body: InterviewTypeUpdate,
    admin: AdminUserDp,
    repo: InterviewTypeRepositoryDp,
    stage_repo: ReportStageTypeRepositoryDp,
):
    dto = await UpdateInterviewTypeUseCase(repo, stage_repo).execute(
        key,
        InterviewTypeUpdateDTO(**body.model_dump(exclude_unset=True)),
        admin.id,
    )
    return _type_out(dto)


@router.post(
    '/interview-types/{key}/archive', response_model=AdminInterviewTypeOut
)
async def archive_interview_type(
    key: str, admin: AdminUserDp, repo: InterviewTypeRepositoryDp
):
    dto = await SetInterviewTypeArchivedUseCase(repo).execute(
        key, True, admin.id
    )
    return _type_out(dto)


@router.post(
    '/interview-types/{key}/restore', response_model=AdminInterviewTypeOut
)
async def restore_interview_type(
    key: str, admin: AdminUserDp, repo: InterviewTypeRepositoryDp
):
    dto = await SetInterviewTypeArchivedUseCase(repo).execute(
        key, False, admin.id
    )
    return _type_out(dto)


@router.delete('/interview-types/{key}', status_code=204)
async def delete_interview_type(
    key: str, admin: AdminUserDp, repo: InterviewTypeRepositoryDp
):
    await DeleteInterviewTypeUseCase(repo).execute(key, admin.id)
    return Response(status_code=204)


# --- report stage types ---------------------------------------------------


@router.get('/report-stage-types', response_model=list[AdminReportStageTypeOut])
async def list_admin_report_stage_types(
    admin: AdminUserDp, repo: ReportStageTypeRepositoryDp
):
    rows = await ListAdminReportStageTypesUseCase(repo).execute()
    return [_stage_out(row) for row in rows]


@router.post(
    '/report-stage-types',
    response_model=AdminReportStageTypeOut,
    status_code=201,
)
async def create_report_stage_type(
    body: ReportStageTypeCreate,
    admin: AdminUserDp,
    repo: ReportStageTypeRepositoryDp,
):
    dto = await CreateReportStageTypeUseCase(repo).execute(
        ReportStageTypeCreateDTO(
            name_en=body.name_en,
            name_pt_br=body.name_pt_br,
            topics=_topics(body.topics),
        ),
        admin.id,
    )
    return _stage_out(dto)


@router.put('/report-stage-types/order', status_code=204)
async def reorder_report_stage_types(
    body: TypeOrder, admin: AdminUserDp, repo: ReportStageTypeRepositoryDp
):
    await ReorderReportStageTypesUseCase(repo).execute(body.keys, admin.id)
    return Response(status_code=204)


@router.patch(
    '/report-stage-types/{key}', response_model=AdminReportStageTypeOut
)
async def update_report_stage_type(
    key: str,
    body: ReportStageTypeUpdate,
    admin: AdminUserDp,
    repo: ReportStageTypeRepositoryDp,
):
    sent = body.model_fields_set
    dto = await UpdateReportStageTypeUseCase(repo).execute(
        key,
        ReportStageTypeUpdateDTO(
            name_en=body.name_en if 'name_en' in sent else None,
            name_pt_br=body.name_pt_br if 'name_pt_br' in sent else None,
            topics=(
                _topics(body.topics)
                if 'topics' in sent and body.topics is not None
                else None
            ),
        ),
        admin.id,
    )
    return _stage_out(dto)


@router.post(
    '/report-stage-types/{key}/archive',
    response_model=AdminReportStageTypeOut,
)
async def archive_report_stage_type(
    key: str, admin: AdminUserDp, repo: ReportStageTypeRepositoryDp
):
    dto = await SetReportStageTypeArchivedUseCase(repo).execute(
        key, True, admin.id
    )
    return _stage_out(dto)


@router.post(
    '/report-stage-types/{key}/restore',
    response_model=AdminReportStageTypeOut,
)
async def restore_report_stage_type(
    key: str, admin: AdminUserDp, repo: ReportStageTypeRepositoryDp
):
    dto = await SetReportStageTypeArchivedUseCase(repo).execute(
        key, False, admin.id
    )
    return _stage_out(dto)


@router.delete('/report-stage-types/{key}', status_code=204)
async def delete_report_stage_type(
    key: str, admin: AdminUserDp, repo: ReportStageTypeRepositoryDp
):
    await DeleteReportStageTypeUseCase(repo).execute(key, admin.id)
    return Response(status_code=204)
