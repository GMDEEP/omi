from typing import Optional

from fastapi import APIRouter
from fastapi import Query, Request, HTTPException

from models import shared
from models import task
from utils.conversations.process_conversation import process_user_expression_measurement_callback
from utils.other import hume

router = APIRouter()


@router.post('/v1/agents/hume/callback', response_model=shared.EmptyResponse, tags=['agent', 'hume', 'callback'])
def hume_expression_measurement_callback(request: Request, data: dict, token: Optional[str] = Query(None)):
    # body untyped: external Hume AI webhook payload, forwarded wholesale to HumeJobCallbackModel.from_dict
    # which defensively parses an arbitrarily-nested prosody predictions structure. Modeling it would
    # duplicate Hume's API schema with no validation benefit since from_dict is the real parser.
    # Authenticate the caller: the callback URL we submit to Hume carries HUME_CALLBACK_SECRET
    # as ?token=. Fail closed: no secret configured means no callback is accepted.
    client = hume.get_hume()
    if not client.is_callback_configured():
        raise HTTPException(status_code=503, detail="Hume callback is not configured")
    if not client.verify_callback_token(token):
        raise HTTPException(status_code=401, detail="Unauthorized")

    job_callback = hume.HumeJobCallbackModel.from_dict("prosody", data)
    if job_callback is None:
        raise HTTPException(status_code=400, detail="Job callback is invalid")

    process_user_expression_measurement_callback(task.TaskActionProvider.HUME, job_callback.job_id, job_callback)

    # Empty response
    return {}
