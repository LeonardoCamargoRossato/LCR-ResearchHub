from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import file_store, research

router = APIRouter(prefix="/api/projects")


class Label(BaseModel):
    name: str = Field(min_length=1, max_length=240)


class QuestionLabel(BaseModel):
    name: str = Field(min_length=1, max_length=12000)


def scope(project, question):
    if project is None and question is None:
        return {}
    with research.lock:
        file_store.previous_version(research.DATA)
        parent = file_store.read_json(file_store.entry(research.DATA, "projects", project)) if project else None
        child = file_store.read_json(file_store.entry(research.DATA, "questions", question)) if question else None
    if not parent or not child or child["project_id"] != str(project):
        raise HTTPException(404, "Pergunta indisponível neste projeto.")
    return {"project_name": parent["name"], "question_name": child["name"]}


@router.get("")
def projects():
    with research.lock:
        file_store.previous_version(research.DATA)
        return file_store.entries(research.DATA, "projects")


@router.post("", status_code=201)
def create_project(payload: Label):
    item = {"id": str(uuid4()), "name": payload.name}
    with research.lock:
        file_store.previous_version(research.DATA)
        file_store.write_json(file_store.entry(research.DATA, "projects", item["id"]), item)
    return item


@router.get("/{project_id}/questions")
def questions(project_id: UUID):
    with research.lock:
        file_store.previous_version(research.DATA)
        return [item for item in file_store.entries(research.DATA, "questions") if item["project_id"] == str(project_id)]


@router.post("/{project_id}/questions", status_code=201)
def create_question(project_id: UUID, payload: QuestionLabel):
    item = {"id": str(uuid4()), "project_id": str(project_id), "name": payload.name}
    with research.lock:
        file_store.previous_version(research.DATA)
        if not file_store.entry(research.DATA, "projects", project_id).exists():
            raise HTTPException(404, "Projeto indisponível.")
        file_store.write_json(file_store.entry(research.DATA, "questions", item["id"]), item)
    return item
