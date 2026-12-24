# bash completion for check-endpoint
#
# Install: source this file from ~/.bashrc, or copy it to
# ~/.local/share/bash-completion/completions/check-endpoint.
# Kept bash 3.2-compatible for the /bin/bash macOS ships.

_check_endpoint() {
    local cur=${COMP_WORDS[COMP_CWORD]}
    local prev=${COMP_WORDS[COMP_CWORD - 1]}
    COMPREPLY=()

    case $prev in
        -a | --user-agent)
            COMPREPLY=($(compgen -W "chrome curl curl-browser edge firefox googlebot pycurl safari" -- "$cur"))
            return
            ;;
        --capture-on)
            COMPREPLY=($(compgen -W "never all failed assert error" -- "$cur"))
            return
            ;;
        --capture-format)
            COMPREPLY=($(compgen -W "out json" -- "$cur"))
            return
            ;;
        # File and directory arguments, plus free-form values: leave COMPREPLY
        # empty so `complete -o default` falls back to readline's filename
        # completion, which handles spaces and trailing slashes properly.
        -c | --count | -t | --timeout | -H | --header | -d | --data | \
            -X | --request | -p | --pin-ip | --cacert | --curves | \
            -b | --cookie | -j | --cookie-jar | --capture-header | \
            --prometheus-port | --prometheus-bind | --capture-dir | \
            --capture-body-limit | --assert-status | --max-total | --max-ttfb | \
            --max-dns | --max-tcp | --max-tls | --max-download | \
            --expect-body | --expect-regex)
            return
            ;;
    esac

    if [[ $cur == -* ]]; then
        COMPREPLY=($(compgen -W "
            -h --help -c --count -t --timeout -4 --ipv4 -6 --ipv6
            --http2 --http2-prior-knowledge --http3-only
            -a --user-agent -H --header -d --data -X --request
            -F --force-dns --reuse -p --pin-ip -P --auto-pin
            -k --insecure --cacert --curves -S --stream
            -b --cookie -j --cookie-jar
            --no-color --show-cookies --stats --tls-info --show-headers
            --server-hints --capture-header --full-cdn
            --prometheus --prometheus-port --prometheus-bind
            --capture-on --capture-dir --capture-format --capture-body-limit
            --capture-no-body --capture-secrets
            --assert-status --max-total --max-ttfb --max-dns --max-tcp
            --max-tls --max-download --expect-body --expect-regex
        " -- "$cur"))
    fi
}

complete -o default -F _check_endpoint check-endpoint
