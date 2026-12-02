# -*- coding: utf-8 -*-
"""Fake credentials for the am-feedback tests. Every value is built from pieces at run time,
so no secret-shaped literal sits in a source file (GitHub push protection)."""

PW = "hunter2" + "xyz"  # the value that the key=value cases must never let through


def _pem():
    head = "-----BEGIN " + "PRIVATE KEY-----"
    foot = "-----END " + "PRIVATE KEY-----"
    return head + "\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\nKcwggSjAgEAAoIBAQC7\n" + foot


# name -> (text that holds the credential, part that must never reach an output,
#          deny-pattern name the scan must report)
FAMILIES = {
    "github-ghp": ("ghp_" + "A" * 36, "ghp_" + "A" * 36, "cred-github-token"),
    "github-gho": ("gho_" + "B" * 36, "gho_" + "B" * 36, "cred-github-token"),
    "github-ghs": ("ghs_" + "C" * 36, "ghs_" + "C" * 36, "cred-github-token"),
    "github-pat": ("github_pat_" + "D" * 22 + "_" + "E" * 40, "D" * 22 + "_" + "E" * 40, "cred-github-token"),
    "sk": ("sk-" + "aB3" * 10, "aB3" * 10, "cred-api-key-shape"),
    "sk-ant": ("sk-ant-" + "api03-" + "Zy9" * 12, "Zy9" * 12, "cred-api-key-shape"),
    "slack-xoxb": ("xoxb-" + "1" * 10 + "-" + "a" * 12, "1" * 10 + "-" + "a" * 12, "cred-slack-token"),
    "slack-xoxa": ("xoxa-" + "2" * 10 + "-" + "b" * 12, "2" * 10 + "-" + "b" * 12, "cred-slack-token"),
    "slack-xoxp": ("xoxp-" + "3" * 10 + "-" + "c" * 12, "3" * 10 + "-" + "c" * 12, "cred-slack-token"),
    "aws-akia": ("AKIA" + "Q" * 16, "Q" * 16, "cred-aws-key-id"),
    "google-aiza": ("AIza" + "Zy" * 17 + "Q", "Zy" * 17 + "Q", "cred-google-api-key"),
    "jwt": ("eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiJ4eXoifQ" + "." + "dBjftJeZ4CVPmB92K27uhbUJU1p1r",
            "dBjftJeZ4CVPmB92K27uhbUJU1p1r", "cred-jwt"),
    "pem": (_pem(), "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC", "cred-private-key-block"),
    "kv-password": ("password=" + PW, PW, "cred-key-value"),
    "kv-passwd-colon": ("passwd: " + PW, PW, "cred-key-value"),
    "kv-secret-quoted": ('secret="' + PW + '"', PW, "cred-key-value"),
    "kv-token": ("token=" + PW, PW, "cred-key-value"),
    "kv-api-key": ("api_key=" + PW, PW, "cred-key-value"),
    "kv-access-key": ("access-key: " + PW, PW, "cred-key-value"),
    "kv-authorization": ("Authorization: " + PW, PW, "cred-key-value"),
    "bearer": ("Bearer " + PW + "zz", PW + "zz", "cred-bearer"),
    "url-userinfo": ("https://jdoe:" + PW + "@host.example/repo", PW, "cred-url-userinfo"),
}
