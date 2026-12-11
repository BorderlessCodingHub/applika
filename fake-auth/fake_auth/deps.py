"""What the routes need from the app ``create_app`` built."""

from typing import Annotated

from fastapi import Depends, Request

from fake_auth.provider import FakeBorderless


def get_provider(request: Request) -> FakeBorderless:
    return request.app.state.provider


def get_page(request: Request) -> str:
    return request.app.state.page


Provider = Annotated[FakeBorderless, Depends(get_provider)]
Page = Annotated[str, Depends(get_page)]
