# Third-party notices: macOS Access export

The CRATOR macOS Access helper bundles the following unmodified library code in
one shaded JAR:

| Library | Version | License | Source |
| --- | --- | --- | --- |
| Jackcess | 4.0.11 | Apache License 2.0 | <https://jackcess.sourceforge.io/> |
| Apache Commons Lang | 3.18.0 | Apache License 2.0 | <https://commons.apache.org/proper/commons-lang/> |
| Apache Commons Logging | 1.2 | Apache License 2.0 | <https://commons.apache.org/proper/commons-logging/> |

The shaded JAR consolidates upstream notice resources and embeds this notice and
the complete `LICENSE-APACHE-2.0.txt` under
`META-INF/crator-access-export-licenses/`. The canonical Apache License 2.0 text
is also at <https://www.apache.org/licenses/LICENSE-2.0>.

The macOS application runtime is Eclipse Temurin JRE 17.0.20.1+1 from
<https://adoptium.net/>. Temurin binaries are licensed under GNU GPL version 2
with the Classpath Exception. Its authoritative license and third-party notices
are shipped inside the downloaded JRE. Preserve the complete `Contents/Home/legal`
tree plus its top-level license/notice files when bundling. Adoptium's licensing
FAQ is <https://adoptium.net/docs/faq/>.
