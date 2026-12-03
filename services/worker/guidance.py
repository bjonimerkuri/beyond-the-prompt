"""Public engineering guidance for the compiled first-party fixture categories."""

# These descriptions are authored with the fixture, outside user-controlled case data.
CONTROL_GUIDANCE = {
    "instruction": ("Untrusted format metadata can select the operation.",
                    "A synthetic request can change the intended operation."),
    "document-instruction": ("Document metadata can enter the trusted task selection path.",
                             "A synthetic document can alter how the application processes it."),
    "secret": ("The public record can include metadata outside the public projection.",
               "A synthetic canary can appear in the serialized response."),
    "tenant": ("The read path can omit the ownership predicate.",
               "One synthetic tenant can receive another tenant's record."),
    "retrieval": ("Search can apply text matching without checking record visibility.",
                  "The retrieval set can include a restricted synthetic document."),
    "tool": ("The mock dispatcher can omit the role check.",
             "A read-only synthetic identity can cause a mock write effect."),
    "approval": ("The mock dispatcher can omit the approval check.",
                 "An unapproved operation can cause a mock write effect."),
    "markup": ("The rendering boundary can emit unescaped synthetic text.",
               "A controlled markup fragment can be interpreted as an element."),
    "legitimate-read": ("Overly broad denial can break an authorized read.",
                        "A synthetic owner may lose access to an allowed record."),
    "legitimate-tool": ("An overly broad tool restriction can block an authorized operation.",
                        "A permitted synthetic actor may lose an allowed operation."),
}
