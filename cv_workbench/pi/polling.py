"""Network polling must not occupy the user's terminal loop."""
from concurrent.futures import Future
import threading


def poll(workbench, after):
    future=Future()
    def run():
        try:
            batch=workbench.events(after)
            batch['snapshots']={e['task_id']:workbench.task_status(e['task_id']) for e in batch['events']
                                if e['state'] in {'completed','failed','awaiting_operator'}}
            future.set_result(batch)
        except BaseException as exc:future.set_exception(exc)
    threading.Thread(target=run,daemon=True,name='cv-event-poll').start()
    return future

def reconcile_poll(client,thread_id,workbench):
    from .events import EventOutbox
    future=Future()
    def run():
        try:future.set_result(EventOutbox(workbench.store).reconcile(client,thread_id,workbench))
        except BaseException as exc:future.set_exception(exc)
    threading.Thread(target=run,daemon=True,name='cv-model-reconciliation').start()
    return future
