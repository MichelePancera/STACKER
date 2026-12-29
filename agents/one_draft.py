"""
Several questions written side by side, saved one at a time in ONE draft: they were asked for together, are read one after
the other, and are added to the bank with one click. Used by the questions made from a document (agents/document_run.py).

CONTRACT. OneDraft(bank, branch="") ; save(title, category, xml, message) -> (the question's file in the bank, the
draft's branch); `branch`: the draft of an earlier press, gone on with while it is open. change(path, xml, message, place) -> the branch: a question there
is already, saved where it is written now (`place`), or in this draft when that is the bank. Safe from several threads.
"""

import dataclasses
import threading


class OneDraft:
    def __init__(self, bank, branch: str = ""):
        self.bank, self._session, self._saving = bank, None, threading.Lock()
        if branch:
            from agents.question_bank import resume_editing_session
            try:
                self._session, _ = resume_editing_session(branch, bank_root=bank.path, layout=bank.layout)
            except (RuntimeError, ValueError, OSError):
                pass   # added to the bank or discarded meanwhile: the next questions get a draft of their own

    def save(self, title: str, category: str, xml: str, message: str) -> tuple:
        from agents import guide_work
        from agents.human_edit import SaveTarget, open_session_for_save
        from agents.new_question import file_name_for, save_path_for
        from agents.question_bank import commit_progress, reserved_new_question_path
        from agents.question_settings import apply_settings
        bank = self.bank
        xml = apply_settings(xml, f"NAME: {' '.join(title.split())}")
        with self._saving, reserved_new_question_path(save_path_for(category, file_name_for(title, set())), bank_root=bank.path,
                                                      layout=bank.layout) as path:
            session = (dataclasses.replace(self._session, relative_path=path) if self._session else
                       open_session_for_save(SaveTarget(branch_name=None, current_xml=""), path, bank_root=bank.path, layout=bank.layout))
            commit_progress(session, path, xml, message[:140])
            self._session = session   # it knows its pull request now
            guide_work._saved_in(bank.name)
            return path, session.branch_name

    def change(self, path: str, xml: str, message: str, place) -> str:
        from agents import guide_work
        from agents.human_edit import open_session_for_save
        from agents.question_bank import commit_progress
        bank = self.bank
        with self._saving:
            session = (dataclasses.replace(self._session, relative_path=path) if self._session and not place.branch_name else
                       open_session_for_save(place, path, bank_root=bank.path, layout=bank.layout))
            commit_progress(session, path, xml, message[:140])
            if not place.branch_name:
                self._session = session
            guide_work._saved_in(bank.name)
            return session.branch_name
