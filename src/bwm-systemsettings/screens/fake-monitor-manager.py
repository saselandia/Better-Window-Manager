#!/usr/bin/env python3
# Gestor de pantallas falso para test-screens-kcm: lee el fixture y registra `apply` sin tocar Hyprland.
import json, os, sys
state = os.environ['BWM_FAKE_STATE']
if sys.argv[1] == 'list':
    print(open(state).read())
elif sys.argv[1] == 'apply':
    data = json.loads(sys.argv[2])
    with open(os.environ['BWM_FAKE_LOG'], 'a') as log:
        log.write(json.dumps(data) + '\n')
    with open(state, 'w') as f:
        json.dump(data, f)
    print('{"status":"success"}')
else:
    sys.exit(2)
