#!/bin/ksh
# ============================================================
# MMI3G-Toolkit — platform detection helper
# Source this from any module script:  . /scripts/common/platform.sh
# (or from SD:  . ${SDPATH}/scripts/common/platform.sh)
# ============================================================
#
# Provides these variables / functions to the sourcing script:
#
#   $MMI_VARIANT      "MMI3G_BASIC" | "MMI3G_HIGH" | "MMI3GP" | "RNS850" | "UNKNOWN"
#   $MMI_VARIANT_ID   "9302" | "9304" | "9308" | "9411" | "9436" | "9478" | ""
#   $MMI_TRAIN        the train name string (e.g. "HN+R_EU_AU_K0942_4"), or "n/a"
#   $MMI_SW_VERSION   main unit software version string, or "n/a"
#   $MMI_HW_SAMPLE    /etc/hwSample contents, or "n/a"
#
# Known variant IDs:
#     9302  MMI 3G Basic (A6 C6 2011, train BBT_EU_P0029_D1; no HDD, and no
#           sed/awk/head/tail/cut/tr on the unit: issue #59)
#     9304  MMI 3G Basic
#     9308  MMI 3G High
#     9411  MMI 3G Plus (A4/A5/A6/A7/A8/Q5/Q7 etc)
#     9436  MMI 3G Plus, Audi A1 8X variant  (per DrGER2)
#     9478  MMI 3G Plus, RNS-850 / VW
#
#   mmi_getTime       wall-clock timestamp (seconds since epoch) —
#                     prefers Harman-Becker getTime over QNX date
#                     because `date` on a just-booted MMI returns
#                     elapsed-since-boot until the CAN gateway
#                     pushes a real time.
#   mmi_logstamp      YYYYMMDD-HHMMSS string suitable for filenames,
#                     using the same getTime-preferred source.
#   mmi_report_card   the card a GEM-button script saves to: the Toolkit
#                     card (toolkit-card.txt) first, and never a 3G Basic's
#                     other card, which can hold its navigation.
#
# Corrections from DrGER2 review (2026-04):
#   * /etc/pci-3g_XXXX.cfg is the authoritative variant identifier
#     on ALL three platforms (Basic/High/Plus). sw_trainname.txt
#     is only populated on 3G+.
#   * RNS-850 is identified by "_VW_" appearing in the train name
#     (e.g. HN+_US_VW_K0711), not by a literal "RNS" string.
#   * Use getTime not date for real wall-clock timestamps.

# ============================================================
# QNX Compatibility Shims
# ============================================================
# QNX 6.3 ships a minimal userland — many standard POSIX/GNU
# utilities are missing.  The functions below provide drop-in
# replacements that activate ONLY when the real command is absent.
# On Linux/macOS the native commands are used unchanged.
# ============================================================

# What a real unit has (probed on an A6 MMI 3G+, K0942_3, 2026-11-27):
#   sed grep cat ls cp mv rm mkdir cksum df netstat ifconfig pidin
#   sloginfo ping date uname use slay mount route touch chmod ln sleep
# and NOT: awk head tail cut tr sort uniq wc xargs find basename dirname
#   printf readlink (nor dd od strings diff md5 tee expr env gzip tar).
# The stand-ins below cover what the toolkit's scripts use, with the
# same file arguments the real tools take. tests/test_unit_tools.py
# checks every on-unit script against this list.
#
# An MMI 3G Basic (variant 9302, A6 C6 2011) has even less: of the text
# tools only grep (issue #59). So head, tail, cut and tr use sed where the
# unit has it (the versions run on the A6) and plain shell where it does not,
# and nothing else here needs sed.
_mmi_sed=""
command -v sed >/dev/null 2>&1 && _mmi_sed=1

# _mmi_pl LINE: prints LINE as it is. ksh's print -r and printf (bash, dash)
# leave backslashes alone; echo turns them into escapes in some shells.
if [ "$(command -v print 2>/dev/null)" = print ]; then
    _mmi_pl() { print -r -- "$1"; }
    _mmi_ch() { print -n -- "$1"; }
elif command -v printf >/dev/null 2>&1; then
    _mmi_pl() { printf '%s\n' "$1"; }
    _mmi_ch() { printf "$1"; }
else
    _mmi_pl() { echo "$1"; }
    _mmi_ch() { echo "$1"; }
fi

# head [-n N | -N] [file...]: sed quits after N lines, so a long pipe stops early
if ! command -v head >/dev/null 2>&1; then
    head() {
        local _n=10
        case "$1" in
            -n) _n="$2"; shift 2 ;;
            -n*) _n="${1#-n}"; shift ;;
            -c|-c*) echo "head: -c is not available on this unit" >&2; return 1 ;;
            -[0-9]*) _n="${1#-}"; shift ;;
        esac
        [ "$_n" -gt 0 ] 2>/dev/null || return 0
        if [ -n "$_mmi_sed" ]; then
            sed "${_n}q" "$@"
            return
        fi
        cat "$@" | (
            _i=0
            while [ "$_i" -lt "$_n" ] && { IFS= read -r _l || [ -n "$_l" ]; }; do
                _mmi_pl "$_l"; _i=$((_i + 1))
            done
        )
    }
fi

# tail [-n N | -N] [file...]: keeps the last N lines in sed's hold space
if ! command -v tail >/dev/null 2>&1; then
    tail() {
        local _n=10
        case "$1" in
            -n) _n="$2"; shift 2 ;;
            -n*) _n="${1#-n}"; shift ;;
            -f|-c|-c*) echo "tail: $1 is not available on this unit" >&2; return 1 ;;
            -[0-9]*) _n="${1#-}"; shift ;;
        esac
        [ "$_n" -gt 0 ] 2>/dev/null || return 0
        if [ -z "$_mmi_sed" ]; then
            # the last N lines in a ring of variables _mmi_t0.._mmi_t(N-1)
            cat "$@" | (
                _c=0
                while IFS= read -r _l || [ -n "$_l" ]; do
                    eval "_mmi_t$((_c % _n))=\$_l"; _c=$((_c + 1))
                done
                _s=0; [ "$_c" -gt "$_n" ] && _s=$((_c - _n))
                while [ "$_s" -lt "$_c" ]; do
                    eval "_mmi_pl \"\$_mmi_t$((_s % _n))\""; _s=$((_s + 1))
                done
            )
        elif [ "$_n" -eq 1 ]; then
            sed -n '$p' "$@"
        else
            sed -e ':a' -e '$q' -e 'N' -e "$((_n + 1)),\$D" -e 'ba' "$@"
        fi
    }
fi

# basename path [suffix]
if ! command -v basename >/dev/null 2>&1; then
    basename() {
        local _p="${1%/}"
        _p="${_p##*/}"
        if [ -n "$2" ]; then
            _p="${_p%$2}"
        fi
        echo "$_p"
    }
fi

# dirname path
if ! command -v dirname >/dev/null 2>&1; then
    dirname() {
        local _d="${1%/}"
        case "$_d" in
            */*) _d="${_d%/*}"; echo "${_d:-/}" ;;
            '') echo "/" ;;
            *) echo "." ;;
        esac
    }
fi

# wc -l [file]: count lines with a read loop
if ! command -v wc >/dev/null 2>&1; then
    wc() {
        if [ "$1" != "-l" ]; then
            echo "wc: only -l is available on this unit" >&2; return 1
        fi
        shift
        local _c=0
        if [ -n "$1" ]; then
            while IFS= read -r _; do _c=$((_c + 1)); done < "$1"
            echo "      $_c $1"
        else
            while IFS= read -r _; do _c=$((_c + 1)); done
            echo "$_c"
        fi
    }
fi

# printf: echo for the simple cases (%s / %d with their arguments)
if ! command -v printf >/dev/null 2>&1; then
    printf() {
        local _fmt="$1"; shift
        case "$_fmt" in
            *%s*|*%d*) echo "$@" ;;
            *)    echo "$_fmt" "$@" ;;
        esac
    }
fi

# awk [-F sep] '{print $N}' [file...]: one field per line, the only program the toolkit uses
if ! command -v awk >/dev/null 2>&1; then
    awk() {
        local _sep="" _prog _field
        case "$1" in
            -F) _sep="$2"; shift 2 ;;
            -F*) _sep="${1#-F}"; shift ;;
        esac
        _prog="$1"; shift
        _field="${_prog#\{print \$}"; _field="${_field%\}}"
        case "$_field" in
            ''|*[!0-9]*)
                echo "awk: only '{print \$N}' is available on this unit" >&2
                return 1 ;;
        esac
        cat "$@" | (
            set -f
            [ -n "$_sep" ] && IFS="$_sep"
            while read -r _line; do
                set -- $_line
                eval "echo \"\${$_field}\""
            done
        )
    }
fi

# cut -d X -f N | -f N- | -c A-B [file...]: sed does the work, or plain shell
if ! command -v cut >/dev/null 2>&1; then
    # _mmi_cut_c LINE A [B]: characters A to B (to the end without B)
    _mmi_cut_c() {
        local _s="$1" _i=1 _o="" _ch
        while [ "$_i" -lt "$2" ] && [ -n "$_s" ]; do _s="${_s#?}"; _i=$((_i + 1)); done
        if [ -z "$3" ]; then _mmi_pl "$_s"; return; fi
        while [ "$_i" -le "$3" ] && [ -n "$_s" ]; do
            _ch="${_s%"${_s#?}"}"; _o="$_o$_ch"; _s="${_s#?}"; _i=$((_i + 1))
        done
        _mmi_pl "$_o"
    }
    # _mmi_cut_f LINE DELIM N [rest]: field N (and the rest of the line with rest)
    _mmi_cut_f() {
        local _s="$1" _i=1
        case "$_s" in *"$2"*) ;; *) _mmi_pl "$_s"; return ;; esac
        while [ "$_i" -lt "$3" ]; do
            case "$_s" in
                *"$2"*) _s="${_s#*"$2"}" ;;
                *) _mmi_pl ""; return ;;
            esac
            _i=$((_i + 1))
        done
        if [ -n "$4" ]; then _mmi_pl "$_s"; else _mmi_pl "${_s%%"$2"*}"; fi
    }
    cut() {
        local _d="	" _f="" _c="" _a _b _q _r
        while [ $# -gt 0 ]; do
            case "$1" in
                -d) _d="$2"; shift 2 ;;
                -d*) _d="${1#-d}"; shift ;;
                -f) _f="$2"; shift 2 ;;
                -f*) _f="${1#-f}"; shift ;;
                -c) _c="$2"; shift 2 ;;
                -c*) _c="${1#-c}"; shift ;;
                *) break ;;
            esac
        done
        if [ -n "$_c" ]; then
            _a="${_c%%-*}"; _b="${_c#*-}"
            [ "$_c" = "$_a" ] && _b="$_a"
            [ -z "$_a" ] && _a=1
            if [ -z "$_mmi_sed" ]; then
                cat "$@" | while IFS= read -r _l || [ -n "$_l" ]; do _mmi_cut_c "$_l" "$_a" "$_b"; done
            elif [ -z "$_b" ]; then
                sed "s/^.\{$((_a - 1))\}//" "$@"
            else
                sed -e "s/^.\{$((_a - 1))\}//" -e "s/^\(.\{0,$((_b - _a + 1))\}\).*/\1/" "$@"
            fi
            return
        fi
        case "$_f" in
            ''|*,*) echo "cut: only -f N, -f N- and -c A-B are available on this unit" >&2; return 1 ;;
        esac
        if [ -z "$_mmi_sed" ]; then
            case "$_f" in
                *-) _a="${_f%-}"; _b=rest ;;
                *)  _a="$_f"; _b="" ;;
            esac
            cat "$@" | while IFS= read -r _l || [ -n "$_l" ]; do _mmi_cut_f "$_l" "$_d" "$_a" "$_b"; done
            return
        fi
        # the delimiter inside a bracket expression; ']' '^' '\' are not supported
        _q="[$_d]"; _r="[^$_d]"
        case "$_f" in
            *-) _a="${_f%-}"
                sed -e "/$_q/!b" -e "s/^\($_r*$_q\)\{$((_a - 1))\}//" -e 't' -e 's/.*//' "$@" ;;
            *)  _a="$_f"
                sed -e "/$_q/!b" -e "s/^\($_r*$_q\)\{$((_a - 1))\}\($_r*\).*/\2/" -e 't' -e 's/.*//' "$@" ;;
        esac
    }
fi

# tr -d SET | tr SET1 SET2 (ranges a-z A-Z 0-9 A-F a-f, and \r \n \t)
if ! command -v tr >/dev/null 2>&1; then
    # the ranges a-z A-Z a-f A-F 0-9 written out (plain shell)
    _tr_set() {
        local _s="$1" _r _x
        for _r in a-z A-Z a-f A-F 0-9; do
            case "$_r" in
                a-z) _x=abcdefghijklmnopqrstuvwxyz ;;
                A-Z) _x=ABCDEFGHIJKLMNOPQRSTUVWXYZ ;;
                a-f) _x=abcdef ;;
                A-F) _x=ABCDEF ;;
                0-9) _x=0123456789 ;;
            esac
            while :; do
                case "$_s" in
                    *"$_r"*) _s="${_s%%"$_r"*}$_x${_s#*"$_r"}" ;;
                    *) break ;;
                esac
            done
        done
        _mmi_pl "$_s"
    }
    # _mmi_tr_line LINE SET1 SET2 [map]: drops SET1's characters, or with map
    # turns each into the one at the same place in SET2
    _mmi_tr_line() {
        local _s="$1" _o="" _ch _a _b _k
        while [ -n "$_s" ]; do
            _ch="${_s%"${_s#?}"}"; _s="${_s#?}"
            _a="$2"; _b="$3"; _k=""
            while [ -n "$_a" ]; do
                if [ "${_a%"${_a#?}"}" = "$_ch" ]; then _k=1; break; fi
                _a="${_a#?}"; _b="${_b#?}"
            done
            if [ -z "$_k" ]; then
                _o="$_o$_ch"
            elif [ -n "$4" ]; then
                _o="$_o${_b%"${_b#?}"}"
            fi
        done
        _mmi_pl "$_o"
    }
    tr() {
        local _s1 _s2 _cr _tab
        if [ -z "$_mmi_sed" ]; then
            if [ "$1" = "-d" ]; then
                case "$2" in
                    '\r') _s1="$(_mmi_ch '\r')" ;;
                    '\n') echo "tr: -d '\\n' is not available on this unit" >&2; cat; return 1 ;;
                    '\t') _s1="$(_mmi_ch '\t')" ;;
                    *) _s1="$(_tr_set "$2")" ;;
                esac
                while IFS= read -r _l || [ -n "$_l" ]; do _mmi_tr_line "$_l" "$_s1" ""; done
                return
            fi
            _s1="$(_tr_set "$1")"; _s2="$(_tr_set "$2")"
            while IFS= read -r _l || [ -n "$_l" ]; do _mmi_tr_line "$_l" "$_s1" "$_s2" map; done
            return
        fi
        _cr="$(echo x | sed 's/x/\r/')"
        _tab="$(echo x | sed 's/x/\t/')"
        if [ "$1" = "-d" ]; then
            case "$2" in
                '\r') sed "s/$_cr//g" ;;
                '\n') echo "tr: -d '\\n' is not available on this unit" >&2; cat; return 1 ;;
                '\t') sed "s/$_tab//g" ;;
                *) _s1="$(_tr_set "$2")"; sed "s/[$_s1]//g" ;;
            esac
            return
        fi
        _s1="$(_tr_set "$1")"; _s2="$(_tr_set "$2")"
        sed "y/$_s1/$_s2/"
    }
fi

# xargs [cmd args...]: runs cmd once per input line (file names with spaces stay whole)
if ! command -v xargs >/dev/null 2>&1; then
    xargs() {
        local _l
        [ $# -eq 0 ] && set -- echo
        while IFS= read -r _l; do
            [ -n "$_l" ] && "$@" "$_l"
        done
    }
fi

# find dir... [-maxdepth N] [-xdev] [-type f|d] [-name PATTERN]: a walk with
# shell globs. -xdev matters on the unit: /mnt/efs-persist has the owner's
# manual disc image (hundreds of MB, on the hard disk) mounted inside it.
if ! command -v find >/dev/null 2>&1; then
    _find_emit() {
        case "$_find_type" in
            f) [ -f "$1" ] || return 0 ;;
            d) [ -d "$1" ] || return 0 ;;
        esac
        if [ -n "$_find_name" ]; then
            case "${1##*/}" in
                $_find_name) ;;
                *) return 0 ;;
            esac
        fi
        echo "$1"
    }
    _find_walk() {
        local _e
        for _e in "$1"/* "$1"/.[!.]*; do
            [ -e "$_e" ] || [ -h "$_e" ] || continue
            _find_emit "$_e"
            if [ -d "$_e" ] && [ ! -h "$_e" ]; then
                # -xdev: a directory something else is mounted on is not walked
                case "$_find_mnts" in *"
$_e
"*) continue ;; esac
                if [ -z "$_find_max" ] || [ "$2" -lt "$_find_max" ]; then
                    _find_walk "$_e" $(($2 + 1))
                fi
            fi
        done
    }
    find() {
        local _dirs="" _d
        _find_type=""; _find_name=""; _find_max=""; _find_mnts=""
        while [ $# -gt 0 ]; do
            case "$1" in
                -maxdepth) _find_max="$2"; shift 2 ;;
                -xdev) _find_mnts="
$(mount 2>/dev/null | while read -r _m1 _m2 _m3 _m4; do [ "$_m2" = on ] && _mmi_pl "$_m3"; done)
"; shift ;;
                -type) _find_type="$2"; shift 2 ;;
                -name) _find_name="$2"; shift 2 ;;
                -print) shift ;;
                -*) echo "find: $1 is not available on this unit" >&2; return 1 ;;
                *) _dirs="$_dirs
$1"; shift ;;
            esac
        done
        [ -z "$_dirs" ] && _dirs="."
        echo "$_dirs" | while IFS= read -r _d; do
            [ -z "$_d" ] && continue
            [ -e "$_d" ] || { echo "find: $_d: No such file or directory" >&2; continue; }
            _find_emit "$_d"
            if [ -d "$_d" ] && [ "${_find_max:-1}" -gt 0 ]; then
                _find_walk "${_d%/}" 1
            fi
        done
    }
fi

# sort / sort -u: no sorting on the unit; -u drops repeated lines (keeps the first)
if ! command -v sort >/dev/null 2>&1; then
    sort() {
        local _u="" _l _seen
        [ "$1" = "-u" ] && { _u=1; shift; }
        if [ -z "$_u" ]; then
            cat "$@"; return
        fi
        _seen="
"
        cat "$@" | while IFS= read -r _l; do
            case "$_seen" in
                *"
$_l
"*) ;;
                *) echo "$_l"; _seen="$_seen$_l
" ;;
            esac
        done
    }
fi

# uniq: drops a line equal to the one before it
if ! command -v uniq >/dev/null 2>&1; then
    uniq() {
        local _l _prev="" _first=1
        cat "$@" | while IFS= read -r _l; do
            if [ -n "$_first" ] || [ "$_l" != "$_prev" ]; then
                echo "$_l"
            fi
            _prev="$_l"; _first=""
        done
    }
fi

# sync — QNX may not have sync; no-op if missing
if ! command -v sync >/dev/null 2>&1; then
    sync() { :; }
fi

# mkdir -p — QNX mkdir exists but -p may not create nested dirs
# Override with a function that creates each path component
_qnx_mkdir_p() {
    # Create each path component one at a time
    # Avoids QNX's "Function not implemented" error with mkdir -p
    local _d="$1"
    local _built=""
    # Handle absolute paths
    case "$_d" in /*) _built="/" ;; esac
    # Save and change IFS to split on /
    local _oldIFS="$IFS"
    IFS="/"
    set -- $_d
    IFS="$_oldIFS"
    for _seg in "$@"; do
        [ -z "$_seg" ] && continue
        _built="${_built}${_seg}"
        [ -d "$_built" ] || mkdir "$_built" 2>/dev/null
        _built="${_built}/"
    done
}

# Override mkdir to handle -p flag on QNX
# Test if mkdir -p actually works; only override if it fails
if ! mkdir -p /tmp/_mmi_test_mkdir_p 2>/dev/null; then
    _real_mkdir=$(command -v mkdir)
    mkdir() {
        if [ "$1" = "-p" ]; then
            shift
            for _d in "$@"; do
                _qnx_mkdir_p "$_d"
            done
        else
            $_real_mkdir "$@"
        fi
    }
else
    rmdir /tmp/_mmi_test_mkdir_p 2>/dev/null
fi

# readlink — QNX 6.3.2 has no readlink; return the path as-is
# or resolve symlinks manually with ls -la
if ! command -v readlink >/dev/null 2>&1; then
    readlink() {
        case "$1" in
            -f) shift
                # Best effort: resolve symlink via ls -la
                _target="$1"
                _link="$(ls -la "$_target" 2>/dev/null)"
                case "$_link" in *' -> '*) _link="${_link##* -> }" ;; *) _link="" ;; esac
                if [ -n "$_link" ]; then
                    echo "$_link"
                else
                    echo "$_target"
                fi
                ;;
            *)  # Simple readlink — just check symlink target
                _link="$(ls -la "$1" 2>/dev/null)"
                case "$_link" in *' -> '*) _link="${_link##* -> }" ;; *) _link="" ;; esac
                if [ -n "$_link" ]; then
                    echo "$_link"
                else
                    echo "$1"
                fi
                ;;
        esac
    }
fi

# ============================================================

# -------- Variant detection (authoritative: /etc/pci-3g_*.cfg) --------
# Identification reads in plain shell: a 3G Basic 9302 has no sed (issue #59).
# _mmi_slog_train: the train from sloginfo lines (text after "+++ Train "),
# without the trailing blanks the 3G Basic's line carries
_mmi_slog_train() {
    local _l _t
    while IFS= read -r _l; do
        case "$_l" in
            *'+++ Train '*)
                _t="${_l##*'+++ Train '}"
                while :; do
                    case "$_t" in
                        *' '|*'	') _t="${_t%?}" ;;
                        *) break ;;
                    esac
                done
                _mmi_pl "$_t"; return 0 ;;
        esac
    done
}
# _mmi_mu_version FILE: the value of the "version = " line
_mmi_mu_version() {
    local _l
    while IFS= read -r _l || [ -n "$_l" ]; do
        case "$_l" in
            'version = '*) _mmi_pl "${_l#'version = '}"; return 0 ;;
        esac
    done < "$1"
}

MMI_VARIANT="UNKNOWN"
MMI_VARIANT_ID=""
if [ -f /etc/pci-3g_9302.cfg ]; then
    # Issue #59: A6 C6 2011, no HDD (navigation on SD card)
    MMI_VARIANT="MMI3G_BASIC"
    MMI_VARIANT_ID="9302"
elif [ -f /etc/pci-3g_9304.cfg ]; then
    MMI_VARIANT="MMI3G_BASIC"
    MMI_VARIANT_ID="9304"
elif [ -f /etc/pci-3g_9308.cfg ]; then
    MMI_VARIANT="MMI3G_HIGH"
    MMI_VARIANT_ID="9308"
elif [ -f /etc/pci-3g_9411.cfg ]; then
    MMI_VARIANT="MMI3GP"
    MMI_VARIANT_ID="9411"
elif [ -f /etc/pci-3g_9436.cfg ]; then
    # DrGER2 2026-04: Audi A1 8X uses a distinct variant ID.
    MMI_VARIANT="MMI3GP"
    MMI_VARIANT_ID="9436"
elif [ -f /etc/pci-3g_9478.cfg ]; then
    MMI_VARIANT="MMI3GP"
    MMI_VARIANT_ID="9478"
else
    # Fallback if the pci-3g_*.cfg pattern is missing for some reason —
    # try globbing. New variant IDs can be slotted into the case below.
    for f in /etc/pci-3g_*.cfg; do
        [ -f "$f" ] || continue
        MMI_VARIANT_ID="${f#/etc/pci-3g_}"
        MMI_VARIANT_ID="${MMI_VARIANT_ID%.cfg}"
        case "$MMI_VARIANT_ID" in
            9302|9304)      MMI_VARIANT="MMI3G_BASIC" ;;
            9308)           MMI_VARIANT="MMI3G_HIGH" ;;
            9411|9436|9478) MMI_VARIANT="MMI3GP" ;;
            *)              MMI_VARIANT="UNKNOWN" ;;
        esac
        break
    done
fi

# -------- Train name (3G+ only populates sw_trainname.txt) --------
MMI_TRAIN="n/a"
if [ -f /dev/shmem/sw_trainname.txt ]; then
    _mmi_t="$(cat /dev/shmem/sw_trainname.txt 2>/dev/null)"
    [ -n "$_mmi_t" ] && MMI_TRAIN="$_mmi_t"
fi
# Basic/High fallback — DrGER2's sloginfo method
if [ "$MMI_TRAIN" = "n/a" ]; then
    _mmi_t="$(sloginfo -m 10000 -s 5 2>/dev/null | _mmi_slog_train)"
    [ -n "$_mmi_t" ] && MMI_TRAIN="$_mmi_t"
fi

# -------- RNS-850 disambiguation --------
# RNS-850 has the "_VW_" infix (e.g. HN+_US_VW_K0711).
# A 9411 unit without _VW_ is a regular A4/A5/A6/A7/A8/Q5/Q7 MMI 3G+;
# 9436 is the A1 8X variant (smaller/cheaper hardware, same MMI 3G+ class);
# 9478 is the VW RNS-850 variant.
if [ "$MMI_VARIANT" = "MMI3GP" ] && echo "$MMI_TRAIN" | grep -q "_VW_"; then
    MMI_VARIANT="RNS850"
fi

# -------- Other identification sources --------
MMI_SW_VERSION="n/a"
if [ -f /etc/version/MainUnit-version.txt ]; then
    _mmi_v="$(_mmi_mu_version /etc/version/MainUnit-version.txt 2>/dev/null)"
    [ -n "$_mmi_v" ] && MMI_SW_VERSION="$_mmi_v"
fi

MMI_HW_SAMPLE="n/a"
if [ -f /etc/hwSample ]; then
    H="$(cat /etc/hwSample 2>/dev/null)"
    [ -n "$H" ] && MMI_HW_SAMPLE="$H"
fi

# -------- Time helpers --------
# DrGER2: QNX `date` returns time-since-boot until the CAN gateway
# delivers wall-clock. `getTime` (Harman-Becker binary) returns the
# real current time provided by the vehicle.
mmi_getTime() {
    if command -v getTime >/dev/null 2>&1; then
        getTime 2>/dev/null
    else
        date +%s 2>/dev/null
    fi
}

# Filename-safe timestamp. Uses getTime when available, falling back
# to date-formatted output. Format is always YYYYMMDD-HHMMSS so log
# filenames sort correctly regardless of source.
mmi_logstamp() {
    # Prefer getTime (epoch seconds) and format with date -r if possible
    if command -v getTime >/dev/null 2>&1; then
        _mmi_t="$(getTime 2>/dev/null)"
        if [ -n "$_mmi_t" ]; then
            # Try date -r (BSD/QNX) to format the epoch value
            if date -r "$_mmi_t" +%Y%m%d-%H%M%S 2>/dev/null; then
                return 0
            fi
            # Last resort: emit the raw epoch seconds (still uniquely sortable)
            echo "epoch-$_mmi_t"
            return 0
        fi
    fi
    # Fall through: QNX date (may be since-boot on a cold MMI)
    date +%Y%m%d-%H%M%S 2>/dev/null
}

# mmi_report_card SLOT...: the card a script started from a GEM button saves
# to. First the Toolkit card: the slot holding toolkit-card.txt, which both
# card builders write. Without one, the first slot with a card, except on a
# 3G Basic, whose navigation can be on the other SD card: there it prints
# nothing and fails, so the script asks for the Toolkit card instead.
mmi_report_card() {
    local _c
    for _c in "$@"; do
        [ -f "${_c}/toolkit-card.txt" ] && { _mmi_pl "${_c}"; return 0; }
    done
    [ "${MMI_VARIANT}" = MMI3G_BASIC ] && return 1
    for _c in "$@"; do
        [ -d "${_c}" ] && { _mmi_pl "${_c}"; return 0; }
    done
    return 1
}

# Reclaim interlock helpers. mmi3g-flashctl runs F3S garbage collection
# every 5 min against /HBpersistence; the /tmp/disableReclaim flag file
# blocks it. Toolkit scripts that do multi-write operations against
# /HBpersistence or /mnt/efs-system should call mmi_reclaim_hold at the
# start of their critical section and rely on the EXIT trap to release
# it. See research/F3S_FORMAT.md for details.
#
# Usage:
#   mmi_reclaim_hold          # set flag + install trap
#   ... critical writes ...
#   mmi_reclaim_release       # optional early release before exit
#
# The trap handles the normal exit path, Ctrl-C, and SIGTERM. If a
# script forgets to call release explicitly, the flag is still cleared
# on script exit.
mmi_reclaim_hold() {
    touch /tmp/disableReclaim 2>/dev/null
    mmi_at_exit 'rm -f /tmp/disableReclaim 2>/dev/null'
}

mmi_reclaim_release() {
    rm -f /tmp/disableReclaim 2>/dev/null
}

# ============================================================
# Module completion + timeout hardening (issues #12 / #13).
# A module that shows running.png must ALWAYS advance the screen
# (to done.png) however it exits, and a hung QNX utility must never
# wedge it. See docs/MODULE_HARDENING.md.
# ============================================================

# Per-heavy-command and whole-run time budgets (seconds). Overridable
# by the environment; defaults are generous for a healthy unit. The whole-run
# budget is a safety net for a hang: ten minutes, as a 3G Basic is slow (#59).
: "${MMI_CMD_BUDGET:=20}"
: "${MMI_RUN_BUDGET:=600}"

# Shared exit dispatch: helpers register cleanups here instead of each
# calling `trap` (which would clobber the others). INT/TERM/HUP re-exit
# so the EXIT handler still runs on a signal/reap.
_MMI_ON_EXIT=""
_mmi_run_exit() { eval "${_MMI_ON_EXIT}"; }
mmi_at_exit() {
    if [ -z "${_MMI_ON_EXIT}" ]; then
        _MMI_ON_EXIT="$1"
        trap _mmi_run_exit EXIT
        trap 'exit' INT TERM HUP
    else
        _MMI_ON_EXIT="${_MMI_ON_EXIT}; $1"
    fi
}

# Show a status PNG on the MMI screen (best-effort, backgrounded).
# $1 = basename under lib/ (running.png, done.png). Uses $SDPATH. A 3G Basic
# shows only the top-left 400x240 of the picture, so it gets the half-size
# copy in lib/basic/ when the card has one (issue #59).
mmi_show_screen() {
    _ss_png="${SDPATH}/lib/$1"
    if [ "${MMI_VARIANT:-}" = MMI3G_BASIC ] && [ -f "${SDPATH}/lib/basic/$1" ]; then
        _ss_png="${SDPATH}/lib/basic/$1"
    fi
    if [ -x "${SDPATH}/bin/showScreen" ] && [ -f "${_ss_png}" ]; then
        "${SDPATH}/bin/showScreen" "${_ss_png}" 2>/dev/null &
    fi
}

# Guarantee the screen advances to $1 (default done.png) however the
# script exits (normal end, crash, signal/reap) — the keystone fix for
# the "stuck on running.png" hang. Call once, right after showing
# running.png; do NOT also emit done.png at the end (the trap owns it).
mmi_arm_completion() {
    _mmi_done_png="${1:-done.png}"
    mmi_at_exit "mmi_show_screen \"${_mmi_done_png}\""
}

# Run a command under a hard time budget so a hung utility cannot wedge
# the module: a hang loses only that command. Redirect at the call site
# (`mmi_run_bounded N cmd > file 2>/dev/null`); the command inherits this
# function's stdout/stderr. The watchdog is /dev/null-redirected so an
# orphaned sleep can never hold a captured stdout pipe open.
mmi_run_bounded() {
    _rb_budget="$1"; shift
    "$@" &
    _rb_pid=$!
    ( sleep "${_rb_budget}"; kill -15 "${_rb_pid}" 2>/dev/null
      sleep 2; kill -9 "${_rb_pid}" 2>/dev/null ) >/dev/null 2>&1 &
    _rb_wd=$!
    wait "${_rb_pid}" 2>/dev/null
    _rb_rc=$?
    kill -9 "${_rb_wd}" 2>/dev/null
    wait "${_rb_wd}" 2>/dev/null
    return ${_rb_rc}
}

