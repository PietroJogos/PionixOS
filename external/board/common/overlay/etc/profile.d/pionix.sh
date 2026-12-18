# Pionix OS shell environment
[ -r /etc/pionix-release ] && . /etc/pionix-release
export PIONIX_VERSION PIONIX_STAGE

PS1='\u@\h:\w\$ '
export PS1

alias ajuda='pionix-help'
alias ll='ls -la'
