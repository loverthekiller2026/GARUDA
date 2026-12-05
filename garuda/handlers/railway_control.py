from __future__ import annotations

import logging

import aiohttp
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from ..config import Settings
from ..lifecycle import notify_restarting

router = Router(name="railway_control")
logger = logging.getLogger(__name__)
API_URL = "https://backboard.railway.com/graphql/v2"


class RailwayAPIError(RuntimeError):
    pass


async def _graphql(settings: Settings, query: str, variables: dict) -> dict:
    required = (settings.railway_api_token, settings.railway_service_id,
                settings.railway_environment_id)
    if not all(required):
        raise RailwayAPIError("Railway control variables are not fully configured.")

    timeout = aiohttp.ClientTimeout(total=20)
    headers = {"Authorization": f"Bearer {settings.railway_api_token}",
               "Content-Type": "application/json"}
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(API_URL, json={"query": query, "variables": variables},
                                    headers=headers) as response:
                if response.status != 200:
                    raise RailwayAPIError(f"Railway API returned HTTP {response.status}.")
                body = await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError) as exc:
        raise RailwayAPIError("Could not connect to Railway API.") from exc

    if body.get("errors"):
        logger.error("Railway GraphQL operation failed: %s", body["errors"])
        raise RailwayAPIError("Railway rejected the operation. Check the API token and resource IDs.")
    return body.get("data") or {}


def _is_owner(message: Message, settings: Settings) -> bool:
    return bool(settings.bot_owner_id and message.from_user
                and message.from_user.id == settings.bot_owner_id)


async def _run_control(message: Message, operation: str) -> None:
    settings = Settings()
    if not _is_owner(message, settings):
        await message.reply("⛔ ഈ command GARUDA owner-ന് മാത്രം ഉപയോഗിക്കാം.")
        return
    if message.chat.type not in {"private", "group", "supergroup"}:
        await message.reply("ഈ command group അല്ലെങ്കിൽ bot DM-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return

    status = await message.answer("⏳ Railway-യുമായി ബന്ധപ്പെടുന്നു…")
    try:
        variables = {"serviceId": settings.railway_service_id,
                     "environmentId": settings.railway_environment_id}
        if operation == "restart":
            data = await _graphql(
                settings,
                "query ServiceInstance($serviceId: String!, $environmentId: String!) { "
                "serviceInstance(serviceId: $serviceId, environmentId: $environmentId) { "
                "latestDeployment { id status } } }",
                variables,
            )
            deployment = (data.get("serviceInstance") or {}).get("latestDeployment") or {}
            deployment_id = deployment.get("id")
            if not deployment_id:
                raise RailwayAPIError("No existing deployment was found to restart.")
            await notify_restarting(message.bot, settings)
            await _graphql(settings,
                "mutation RestartDeployment($id: String!) { deploymentRestart(id: $id) }",
                {"id": deployment_id})
            await status.edit_text("🔄 Railway service restart request വിജയകരമായി അയച്ചു.")
        else:
            data = await _graphql(
                settings,
                "mutation RedeployService($serviceId: String!, $environmentId: String!) { "
                "serviceInstanceRedeploy(serviceId: $serviceId, environmentId: $environmentId) }",
                variables,
            )
            deployment_id = data.get("serviceInstanceRedeploy")
            suffix = f"\nDeployment ID: <code>{deployment_id}</code>" if deployment_id else ""
            await status.edit_text("🚀 Railway redeploy request വിജയകരമായി അയച്ചു." + suffix)
    except RailwayAPIError as exc:
        await status.edit_text(f"❌ {str(exc)}")
    except Exception:
        logger.exception("Unexpected Railway control failure.")
        await status.edit_text("❌ Railway operation പരാജയപ്പെട്ടു. Runtime logs പരിശോധിക്കുക.")


@router.message(Command("restart"))
async def restart_command(message: Message) -> None:
    await _run_control(message, "restart")


@router.message(Command("redeploy"))
async def redeploy_command(message: Message) -> None:
    await _run_control(message, "redeploy")
