# Security and local access

Run with ordinary user privileges and connect only trusted MCP clients. The server uses local standard input and output. It can read design data, write files, open KiCad programs, modify designs and save unsaved edits. It does not confine paths to the repository. Use copies for untrusted designs. Review tool approvals and check the target path before applying changes.

Keep local config, generated bindings, credentials, private designs, absolute paths and reports out of public issues. For sensitive reports contact the repository owner privately. Include the affected version and a minimal sanitized example.
