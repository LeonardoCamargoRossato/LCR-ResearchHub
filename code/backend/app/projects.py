from contextlib import closing
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .research import db

router = APIRouter(prefix="/api/projects")


class Label(BaseModel):
    name: str = Field(min_length=1, max_length=240)


class QuestionLabel(BaseModel):
    name: str = Field(min_length=1, max_length=12000)


def scope(project, question):
    if project is None and question is None:
        return {}
    with closing(db()) as conn:
        row = conn.execute(
            "SELECT p.name,q.name FROM questions q JOIN projects p ON p.id=q.project_id WHERE p.id=? AND q.id=?",
            (str(project), str(question)),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Pergunta indisponível neste projeto.")
    return {"project_name": row[0], "question_name": row[1]}


@router.get("")
def projects():
    with closing(db()) as conn:
        return [{"id": k, "name": name} for k, name in conn.execute("SELECT id,name FROM projects ORDER BY rowid")]


@router.post("", status_code=201)
def create_project(payload: Label):
    identifier = str(uuid4())
    with closing(db()) as conn, conn:
        conn.execute("INSERT INTO projects VALUES (?,?)", (identifier, payload.name))
    return {"id": identifier, "name": payload.name}


@router.get("/{project_id}/questions")
def questions(project_id: UUID):
    with closing(db()) as conn:
        return [{"id": k, "name": name} for k, name in conn.execute(
            "SELECT id,name FROM questions WHERE project_id=? ORDER BY rowid", (str(project_id),))]


@router.post("/{project_id}/questions", status_code=201)
def create_question(project_id: UUID, payload: QuestionLabel):
    identifier = str(uuid4())
    with closing(db()) as conn, conn:
        if not conn.execute("SELECT 1 FROM projects WHERE id=?", (str(project_id),)).fetchone():
            raise HTTPException(404, "Projeto indisponível.")
        conn.execute("INSERT INTO questions VALUES (?,?,?)", (identifier, str(project_id), payload.name))
    return {"id": identifier, "project_id": str(project_id), "name": payload.name}
