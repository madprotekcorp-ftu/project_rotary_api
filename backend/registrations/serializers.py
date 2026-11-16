"""Output shapes for registrations (contract Registration object and admin views)."""

from api.storage import signed_url

from .models import FileKind


def file_url(f):
    return signed_url(f.storage_key, mime=f.mime)


def _file_brief(f, with_url=True):
    out = {'id': str(f.id), 'original_name': f.original_name}
    if with_url:
        out['url'] = file_url(f)
    return out


def registration_out(reg, files=None):
    files = list(reg.files.all()) if files is None else files
    photos = [f for f in files if f.kind == FileKind.PHOTO]
    id_proofs = [f for f in files if f.kind == FileKind.ID_PROOF]
    acks = [f for f in files if f.kind == FileKind.PAYMENT_ACK]
    return {
        'id': str(reg.id),
        'reg_no': reg.reg_no,
        'status': reg.status,
        'step': reg.step,
        'full_name': reg.full_name,
        'dob': reg.dob,
        'age': reg.age,
        'marital_status': reg.marital_status or None,
        'occupation': reg.occupation,
        'city': reg.city,
        'address': reg.address,
        'mobile': reg.mobile,
        'whatsapp': reg.whatsapp,
        'email': reg.email,
        'education': reg.education,
        'profession': reg.profession,
        'hobbies': reg.hobbies,
        'talents': reg.talents,
        'pageant_before': reg.pageant_before,
        'awards': reg.awards,
        'instagram': reg.instagram,
        'intro': reg.intro,
        'photos': [_file_brief(f) for f in photos],
        'id_proof_type': reg.id_proof_type or None,
        'id_proof': _file_brief(id_proofs[0]) if id_proofs else None,
        'decl_info_correct': reg.decl_info_correct,
        'decl_rules': reg.decl_rules,
        'decl_rehearsals': reg.decl_rehearsals,
        'decl_media_consent': reg.decl_media_consent,
        'decl_no_guarantee': reg.decl_no_guarantee,
        'decl_terms': reg.decl_terms,
        'payment_mode': reg.payment_mode or None,
        'payment_status': reg.payment_status,
        'payment_ack': [_file_brief(f) for f in acks],
        'admin_note': reg.admin_note,
        'submitted_at': reg.submitted_at,
    }


def file_out(f):
    return {'id': str(f.id), 'kind': f.kind, 'url': file_url(f), 'size_bytes': f.size_bytes}


def admin_file_out(f):
    return {'id': str(f.id), 'kind': f.kind, 'original_name': f.original_name, 'mime': f.mime,
            'size_bytes': f.size_bytes}


def summary_out(reg, first_photo=None):
    return {
        'id': str(reg.id),
        'reg_no': reg.reg_no,
        'full_name': reg.full_name,
        'email': reg.email,
        'mobile': reg.mobile,
        'city': reg.city,
        'age': reg.age,
        'status': reg.status,
        'payment_status': reg.payment_status,
        'payment_mode': reg.payment_mode or None,
        'submitted_at': reg.submitted_at,
        'photo_url': signed_url(first_photo.storage_key, mime=first_photo.mime) if first_photo else None,
    }


def note_out(note):
    return {'id': str(note.id), 'text': note.text,
            'author': {'id': str(note.admin_id), 'name': note.admin.name}, 'created_at': note.created_at}


def history_out(h):
    return {
        'id': str(h.id),
        'from_status': h.from_status,
        'to_status': h.to_status,
        'note': h.note,
        'actor': {'id': str(h.actor_admin_id), 'name': h.actor_admin.name} if h.actor_admin_id else None,
        'created_at': h.created_at,
    }
