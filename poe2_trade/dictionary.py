
def result_list(data):
    if isinstance(data, dict) and isinstance(data.get("result"), list):
        return data["result"]
    return data if isinstance(data, list) else []

def league_names(raw):
    out=[]
    for x in result_list(raw):
        if isinstance(x,dict):
            name=x.get("id") or x.get("name")
            if name: out.append(str(name))
        elif isinstance(x,str):
            out.append(x)
    return list(dict.fromkeys(out))

def item_groups(raw):
    groups=[]
    for group in result_list(raw):
        if not isinstance(group,dict): continue
        label=str(group.get("label") or group.get("id") or "Other")
        entries=[]
        for entry in group.get("entries",[]) or []:
            if not isinstance(entry,dict): continue
            base=entry.get("type") or entry.get("text")
            if base:
                entries.append((str(entry.get("text") or base),str(base)))
        if entries: groups.append((label,entries))
    return groups

def category_options(raw):
    """Read only type_filters.category option values, never status options."""
    out=[]
    for group in result_list(raw):
        if not isinstance(group,dict):
            continue
        for flt in group.get("filters",[]) or []:
            if not isinstance(flt,dict) or flt.get("id") != "category":
                continue
            option=flt.get("option") or {}
            for entry in option.get("options",[]) or []:
                if not isinstance(entry,dict):
                    continue
                value=entry.get("id")
                label=entry.get("text") or entry.get("label") or value
                if value:
                    out.append((str(label),str(value)))
    # Stable unique values.
    seen=set()
    return [(label,value) for label,value in out
            if not (value in seen or seen.add(value))]

def stat_entries(raw):
    out=[]
    for group in result_list(raw):
        if not isinstance(group,dict): continue
        category=str(group.get("label") or group.get("id") or "Modifiers")
        for entry in group.get("entries",[]) or []:
            if isinstance(entry,dict) and entry.get("id"):
                out.append((str(entry.get("text") or entry["id"]),str(entry["id"]),category))
    return out
