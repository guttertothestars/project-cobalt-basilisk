# dify/

Dify DSL exports (YAML) for every app: the baseline app and one workflow app per stage.
Export from Dify (app menu -> Export DSL) after each prompt change and commit, so versions are tracked.
Import into Dify Cloud to move a build between environments.

Do not export with secrets included. App `app-` keys live in `.env`, never here.
