"""
Every browser event the NDT page listens for, to the handler for it.

The page is markup with one delegated handler in the browser (style.WIRING);
what that handler emits arrives here.
"""

from nicegui import ui

from features.ndt import (asides, confirming, correcting, excel, pieces, rail,
                          reading, removal, runs, style, table, tomerit,
                          welds)
from features.ndt import route as file_route
from features.ndt.pagestate import Page


def wire(state: Page):
    """One handler for every put-it-right button, and one dialog behind it."""
    ui.add_head_html(style.WIRING)
    ui.on('ndt_fix',
          lambda event: correcting.open_fix(state, getattr(event, 'args', None)))
    ui.on('ndt_skip',
          lambda event: reading.skip_folder(state, getattr(event, 'args', None)))
    ui.on('ndt_sort',
          lambda event: table.sorted_by(state, getattr(event, 'args', None)))
    ui.on('ndt_fold',
          lambda event: pieces.folded(state, getattr(event, 'args', None)))
    ui.on('ndt_open',
          lambda event: table.toggle_joint(state, getattr(event, 'args', None)))
    ui.on('ndt_tab',
          lambda event: asides.tab_chosen(state, getattr(event, 'args', None)))
    ui.on('ndt_forget', lambda _event: rail.forget(state))
    ui.on('ndt_shape',
          lambda event: reading.use_shape(state, getattr(event, 'args', None)))
    ui.on('ndt_useall', lambda _event: reading.use_all(state))
    file_route.wire()
    ui.on('ndt_look_insp', lambda _event: tomerit.look_for_inspections(state))
    ui.on('ndt_when',
          lambda event: tomerit.when_chosen(state, getattr(event, 'args', None)))
    ui.on('ndt_tick',
          lambda event: tomerit.tick(state, getattr(event, 'args', None)))
    ui.on('ndt_send', lambda _event: runs.send_ticked(state))
    ui.on('ndt_tickall',
          lambda event: tomerit.tick_all(state, bool(getattr(event, 'args', False))))
    ui.on('ndt_run_on',
          lambda event: runs.run_on(state, getattr(event, 'args', None)))
    ui.on('ndt_run_done',
          lambda event: runs.run_done(state, getattr(event, 'args', None)))
    ui.on('ndt_run_failed',
          lambda event: runs.run_failed(state, getattr(event, 'args', None)))
    ui.on('ndt_run_stopped',
          lambda event: runs.run_stopped(state, getattr(event, 'args', None)))
    ui.on('ndt_run_all',
          lambda event: runs.run_all(state, getattr(event, 'args', None)))
    ui.on('ndt_stop', lambda _event: runs.stop_run(state))
    ui.on('ndt_takeoff', lambda _event: removal.ask_remove(state))
    ui.on('ndt_widen', lambda _event: removal.reopen_remove(state, True))
    ui.on('ndt_narrow', lambda _event: removal.reopen_remove(state, False))
    ui.on('ndt_doremove', lambda _event: removal.do_remove(state))
    ui.on('ndt_approve', lambda _event: confirming.ask_approver(state))
    ui.on('ndt_doapprove',
          lambda event: confirming.do_approve(state, getattr(event, 'args', None)))
    ui.on('ndt_noapprove', lambda _event: confirming.shut_approver(state))
    ui.on('ndt_confirmme', lambda _event: confirming.confirm_as_me(state))
    ui.on('ndt_undoall', lambda _event: asides.undo_all(state))
    ui.on('ndt_toxl', lambda _event: excel.to_excel(state))
    ui.on('ndt_fromxl',
          lambda event: excel.from_excel(state, getattr(event, 'args', None)))
    ui.on('ndt_where',
          lambda event: tomerit.look_inside(state, getattr(event, 'args', None)))
    ui.on('ndt_pickinsp',
          lambda event: tomerit.pick_inspection(state, getattr(event, 'args', None)))
    ui.on('ndt_dates',
          lambda event: tomerit.dates(state, getattr(event, 'args', None)))
    ui.on('ndt_undo',
          lambda event: asides.undo_one(state, getattr(event, 'args', None)))
    ui.on('ndt_riser',
          lambda event: correcting.choose_riser(state, str(getattr(event, 'args', '')
                                                           or '')))
    ui.on('ndt_pick',
          lambda event: correcting.chip_picked(state, getattr(event, 'args', None)))
    ui.on('ndt_fixdo',
          lambda event: correcting.fix_done(state, getattr(event, 'args', None)))
    ui.on('ndt_weldpick', lambda _event: welds.ask_weld(state))
    ui.on('ndt_welddo',
          lambda event: welds.weld_done(state, getattr(event, 'args', None)))
    ui.on('ndt_weldoff',
          lambda event: welds.weld_off(state, getattr(event, 'args', None)))
    ui.on('ndt_riserdo',
          lambda event: correcting.riser_done(state, getattr(event, 'args', None)))
    ui.on('ndt_disown',
          lambda event: asides.disown(state, str(getattr(event, 'args', '') or '')))
    ui.on('ndt_look',
          lambda event: table.noted(state, 'look',
                                    str(getattr(event, 'args', '') or '')))
    ui.on('ndt_only',
          lambda event: table.noted(state, 'hide_done',
                                    bool(getattr(event, 'args', False))))
