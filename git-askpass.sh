#!/bin/sh
# GIT_ASKPASS: fornece utilizador/token ao git sem o token passar por argumentos.
# O token vive em ~/.config/cyber-calendar/gh_token (chmod 600, fora do repositório).
case "$1" in
  Username*) echo "x-access-token" ;;
  *) cat "$HOME/.config/cyber-calendar/gh_token" ;;
esac
