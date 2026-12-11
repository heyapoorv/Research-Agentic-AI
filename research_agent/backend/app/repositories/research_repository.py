"""
ResearchProjectRepository, ResearchRunRepository, ResearchTaskRepository.
"""
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import RunStatus, TaskStatus
from app.models.research import ResearchProject, ResearchRun, ResearchTask
from app.repositories.base import BaseRepository


class ResearchProjectRepository(BaseRepository[ResearchProject]):
    model = ResearchProject

    async def list_for_owner(self, owner_id: str) -> Sequence[ResearchProject]:
        result = await self._session.execute(
            select(ResearchProject).where(ResearchProject.owner_id == owner_id)
        )
        return result.scalars().all()

    async def create_project(self, owner_id: str, title: str, description: str | None = None) -> ResearchProject:
        project = ResearchProject(owner_id=owner_id, title=title, description=description)
        return await self.create(project)


class ResearchRunRepository(BaseRepository[ResearchRun]):
    model = ResearchRun

    async def list_for_project(self, project_id: str) -> Sequence[ResearchRun]:
        result = await self._session.execute(
            select(ResearchRun).where(ResearchRun.project_id == project_id)
        )
        return result.scalars().all()

    async def create_run(self, project_id: str, query: str) -> ResearchRun:
        run = ResearchRun(project_id=project_id, query=query)
        return await self.create(run)

    async def update_status(self, run_id: str, status: RunStatus, error: str | None = None) -> ResearchRun | None:
        run = await self.get(run_id)
        if run:
            run.status = status
            if error:
                run.error_message = error
            await self._session.flush()
            await self._session.refresh(run)
        return run

    async def set_thread_id(self, run_id: str, thread_id: str) -> None:
        run = await self.get(run_id)
        if run:
            run.langgraph_thread_id = thread_id
            await self._session.flush()


class ResearchTaskRepository(BaseRepository[ResearchTask]):
    model = ResearchTask

    async def list_for_run(self, run_id: str) -> Sequence[ResearchTask]:
        result = await self._session.execute(
            select(ResearchTask)
            .where(ResearchTask.run_id == run_id)
            .order_by(ResearchTask.task_index)
        )
        return result.scalars().all()

    async def bulk_create(self, tasks: list[ResearchTask]) -> list[ResearchTask]:
        for task in tasks:
            self._session.add(task)
        await self._session.flush()
        for task in tasks:
            await self._session.refresh(task)
        return tasks

    async def update_status(self, task_id: str, status: TaskStatus, error: str | None = None) -> ResearchTask | None:
        task = await self.get(task_id)
        if task:
            task.status = status
            if error:
                task.error_message = error
            await self._session.flush()
        return task
