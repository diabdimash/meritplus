"""
Generating: a certificate per selected row, from the sheet as it stands.
"""

import asyncio

from core.job_manager import job_manager
from core.logger import logger
from features.cos import codes, convert, templates
from features.cos.gate import _missing_for
from features.cos.generator import COSGenerator
from features.cos.merit_names import _site_for
from features.cos.state import KIND, _busy, _redraw_actions, _say
from features.cos.table import _chosen, _render_table


def _generate(state: dict, panels: dict):
    """Generate a certificate per row, from the sheet as it stands."""
    generator = COSGenerator()
    template = state['template'].value
    if not template or not templates.path_for(template):
        _say(state, 'No Word template to generate from. Add one under Templates.',
             'caution')
        return

    chosen = _chosen(state)
    if not chosen:
        _say(state, 'Nothing is selected', 'caution')
        return

    # Said before the run rather than after it. Without a converter the PDFs
    # were simply not written, and the run reported success with nothing in it.
    if state['pdf'].value and not convert.converter():
        _say(state, 'This machine has neither Microsoft Word nor LibreOffice, '
                    'so no PDF can be made. Turn PDF off to generate Word '
                    'documents, or install LibreOffice.', 'caution')
        return

    # Refused rather than skipped. Generating the readable ones and quietly
    # dropping the rest hands over a batch that looks complete and is not, and
    # the missing ones are exactly the certificates somebody will look for.
    short = [(index, _missing_for(state['rows'][index])) for index in chosen]
    short = [(index, missing) for index, missing in short if missing]
    if short:
        first = state['rows'][short[0][0]]
        name = first.get('SerialNum') or first.get('CustomerRefNum') or 'a joint'
        _say(state,
             f'{len(short)} of {len(chosen)} selected joints cannot be '
             f'certified yet. {name} has no {", no ".join(short[0][1])}. '
             f'Fill them from Merit, type them in, or deselect them.',
             'caution')
        _render_table(state)
        return

    # Printed on the document: what the customer calls the rig, not how Merit
    # files the site. Merit has "Noble Venturer Offshore"; the certificate says
    # "Venturer".
    common = {
        'Customer': codes.customer_label(state['customer'].value or ''),
        'Rig': codes.rig_label(state['rig'].value or ''),
        'RiserType': state['riser_type'].value or '',
        'ProjectNo': state['project'].value or '',
    }
    rows = [{**common, **state['rows'][index]} for index in chosen]

    _busy(state, f'Generating {len(rows)} certificates')
    asyncio.create_task(_run_generate(
        state=state, panels=panels, generator=generator,
        template=str(templates.path_for(template)), rows=rows,
        output_pdf=state['pdf'].value, output_word=state['word'].value,
        owner=state['owner'], site_id=_site_for(state['rig'].value or ''),
    ))


async def _run_generate(state, panels, generator, template, rows,
                        output_pdf, output_word, owner, site_id):
    job = job_manager.create_job(f'{len(rows)} certificates', owner=owner,
                                 kind=KIND)
    # Everything filing needs, kept from before the documents were written.
    job.payload['rows'] = [dict(entry) for entry in rows]
    job.payload['site_id'] = site_id

    def work(current_job, *_):
        return generator.generate_bulk(
            template_path=template, data_rows=rows,
            output_pdf=output_pdf, output_word=output_word,
            progress_callback=lambda done, total, name:
                current_job.progress.update(done, total, f'{name}'),
        )

    try:
        await job_manager.submit_job(job, work)
    except Exception as exc:
        logger.error(f"Generation failed: {exc}")
        state['busy'] = None
        _say(state, f'Generation failed: {exc}', 'critical')
        _redraw_actions(state, panels)
