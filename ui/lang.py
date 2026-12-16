# Copyright (c) 2021 Shiburizu. Licensed under the MIT License (see LICENSE).
import logging
import json

from config import resource_path

with open(resource_path('ui', 'strings.json'), encoding='utf-8') as f:
    LOC_STRINGS = json.load(f)

#TODO LOC_STRINGS
#Map Option combo boxes to localized choices, including online menu
#Concerto.kv ResourceScreen Button Labels
#CCCaster Error LOC_STRINGS in mbaacc.py
#discord presences - maybe dont?
current_lang = "EN"

def localize(s,v=None):
    s = s.upper()
    if s in LOC_STRINGS:
        if current_lang in LOC_STRINGS[s]:
            if v:
                return LOC_STRINGS[s][current_lang] % v
            else:
                return LOC_STRINGS[s][current_lang]
    logging.warning('ConcertoLang: MISSING "%s" (%s)' % (s,current_lang)) 
    return 'MISSING "%s" (%s)' % (s,current_lang)
