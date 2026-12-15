//! Join the drone's own Wi-Fi and switch back afterwards (segment F2).
//!
//! The Penguin's Pi makes its own hotspot. To fly, the laptop joins it; after
//! class it goes back to the school network. Windows uses `netsh wlan`,
//! Linux uses NetworkManager's `nmcli`. No shell is involved: every value is
//! passed as its own argument, and the Wi-Fi profile file is XML-escaped.
//!
//! This file has no Tauri code, so its parsers can be tested on their own:
//! `rustc --edition 2021 --test src/wifi.rs -o /tmp/wifi && /tmp/wifi`.

use std::process::Command;

#[derive(Debug, Clone, PartialEq)]
pub struct Network {
    pub ssid: String,
    /// 0 to 100
    pub signal: u8,
    pub secure: bool,
}

/// A Wi-Fi name we will pass on: 1 to 32 characters, nothing invisible.
pub fn valid_ssid(s: &str) -> bool {
    !s.is_empty() && s.len() <= 32 && !s.chars().any(|c| c.is_control())
}

/// WPA passwords are 8 to 63 characters; open networks have none.
pub fn valid_password(p: &str) -> bool {
    p.is_empty() || (p.len() >= 8 && p.len() <= 63 && !p.chars().any(|c| c.is_control()))
}

fn xml_escape(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;").replace('\'', "&apos;")
}

fn value_after_colon(line: &str) -> Option<String> {
    line.split_once(':').map(|(_, v)| v.trim().to_string())
}

/// `netsh wlan show interfaces`: the SSID we're on (the "SSID" line, not "BSSID").
pub fn parse_netsh_current(out: &str) -> Option<String> {
    out.lines()
        .map(str::trim)
        .find(|l| l.starts_with("SSID") && !l.starts_with("SSIDs"))
        .and_then(value_after_colon)
        .filter(|s| !s.is_empty())
}

/// `netsh wlan show networks mode=bssid`
pub fn parse_netsh_networks(out: &str) -> Vec<Network> {
    let mut list: Vec<Network> = Vec::new();
    for line in out.lines().map(str::trim) {
        if line.starts_with("SSID ") && !line.starts_with("SSIDs") {
            let ssid = value_after_colon(line).unwrap_or_default();
            list.push(Network { ssid, signal: 0, secure: true });
        } else if let Some(n) = list.last_mut() {
            if line.starts_with("Authentication") {
                n.secure = !value_after_colon(line).unwrap_or_default().eq_ignore_ascii_case("Open");
            } else if line.starts_with("Signal") && n.signal == 0 {
                let v = value_after_colon(line).unwrap_or_default();
                n.signal = v.trim_end_matches('%').trim().parse().unwrap_or(0);
            }
        }
    }
    tidy(list)
}

/// `nmcli -t -f ACTIVE,SSID,SIGNAL,SECURITY dev wifi list` (colons inside names come escaped as `\:`).
pub fn parse_nmcli(out: &str) -> (Option<String>, Vec<Network>) {
    let mut current = None;
    let mut list = Vec::new();
    for line in out.lines() {
        let mut fields = Vec::new();
        let mut cur = String::new();
        let mut esc = false;
        for c in line.chars() {
            if esc {
                cur.push(c);
                esc = false;
            } else if c == '\\' {
                esc = true;
            } else if c == ':' {
                fields.push(std::mem::take(&mut cur));
            } else {
                cur.push(c);
            }
        }
        fields.push(cur);
        if fields.len() < 4 {
            continue;
        }
        let n = Network {
            ssid: fields[1].clone(),
            signal: fields[2].parse().unwrap_or(0),
            secure: !fields[3].is_empty() && fields[3] != "--",
        };
        if fields[0] == "yes" {
            current = Some(n.ssid.clone());
        }
        list.push(n);
    }
    (current, tidy(list))
}

/// One row per name, strongest first, hidden networks left out.
fn tidy(list: Vec<Network>) -> Vec<Network> {
    let mut out: Vec<Network> = Vec::new();
    for n in list.into_iter().filter(|n| !n.ssid.is_empty()) {
        match out.iter_mut().find(|o| o.ssid == n.ssid) {
            Some(o) if o.signal < n.signal => *o = n,
            Some(_) => {}
            None => out.push(n),
        }
    }
    out.sort_by(|a, b| b.signal.cmp(&a.signal).then(a.ssid.cmp(&b.ssid)));
    out
}

/// A Windows Wi-Fi profile for a WPA2 (or open) network.
pub fn windows_profile(ssid: &str, password: &str) -> String {
    let name = xml_escape(ssid);
    let security = if password.is_empty() {
        "<authEncryption><authentication>open</authentication><encryption>none</encryption><useOneX>false</useOneX></authEncryption>".to_string()
    } else {
        format!(
            "<authEncryption><authentication>WPA2PSK</authentication><encryption>AES</encryption><useOneX>false</useOneX></authEncryption>\
             <sharedKey><keyType>passPhrase</keyType><protected>false</protected><keyMaterial>{}</keyMaterial></sharedKey>",
            xml_escape(password)
        )
    };
    format!(
        "<?xml version=\"1.0\"?>\
         <WLANProfile xmlns=\"http://www.microsoft.com/networking/WLAN/profile/v1\">\
         <name>{name}</name><SSIDConfig><SSID><name>{name}</name></SSID></SSIDConfig>\
         <connectionType>ESS</connectionType><connectionMode>manual</connectionMode>\
         <MSM><security>{security}</security></MSM></WLANProfile>"
    )
}

fn run(program: &str, args: &[&str]) -> Result<String, String> {
    let mut cmd = Command::new(program);
    cmd.args(args);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW: no black box flashing up
    }
    let out = cmd.output().map_err(|e| format!("Couldn't run {program}: {e}"))?;
    let text = String::from_utf8_lossy(&out.stdout).to_string();
    if out.status.success() {
        Ok(text)
    } else {
        let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
        Err(if err.is_empty() { text.trim().to_string() } else { err })
    }
}

/// (the network we're on, the networks we can see)
pub fn scan() -> Result<(Option<String>, Vec<Network>), String> {
    if cfg!(windows) {
        let current = parse_netsh_current(&run("netsh", &["wlan", "show", "interfaces"])?);
        let list = parse_netsh_networks(&run("netsh", &["wlan", "show", "networks", "mode=bssid"])?);
        Ok((current, list))
    } else if cfg!(target_os = "linux") {
        let _ = run("nmcli", &["dev", "wifi", "rescan"]);
        Ok(parse_nmcli(&run("nmcli", &["-t", "-f", "ACTIVE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list"])?))
    } else {
        Err("Joining Wi-Fi from the app works on Windows and Linux. Use the Wi-Fi menu on this computer.".into())
    }
}

/// Join `ssid`. With an empty password, use the profile the computer already has.
pub fn join(ssid: &str, password: &str) -> Result<(), String> {
    if !valid_ssid(ssid) {
        return Err("That Wi-Fi name doesn't look right".into());
    }
    if !valid_password(password) {
        return Err("Wi-Fi passwords are 8 to 63 characters".into());
    }
    if cfg!(windows) {
        if !password.is_empty() {
            let path = std::env::temp_dir().join("penguin-link-wifi.xml");
            std::fs::write(&path, windows_profile(ssid, password)).map_err(|e| e.to_string())?;
            let file = format!("filename={}", path.display());
            let added = run("netsh", &["wlan", "add", "profile", &file, "user=current"]);
            let _ = std::fs::remove_file(&path);
            added?;
        }
        let name = format!("name={ssid}");
        run("netsh", &["wlan", "connect", &name]).map(|_| ())
    } else if cfg!(target_os = "linux") {
        if password.is_empty() {
            run("nmcli", &["connection", "up", "id", ssid]).or_else(|_| run("nmcli", &["dev", "wifi", "connect", ssid])).map(|_| ())
        } else {
            run("nmcli", &["dev", "wifi", "connect", ssid, "password", password]).map(|_| ())
        }
    } else {
        Err("Joining Wi-Fi from the app works on Windows and Linux. Use the Wi-Fi menu on this computer.".into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn netsh_parsing() {
        let iface = "    Name                   : Wi-Fi\n    State                  : connected\n    SSID                   : School-WiFi\n    BSSID                  : aa:bb:cc:dd:ee:ff\n";
        assert_eq!(parse_netsh_current(iface).as_deref(), Some("School-WiFi"));
        assert_eq!(parse_netsh_current("    State : disconnected\n"), None);
        let nets = "There are 2 networks currently visible.\n\nSSID 1 : Penguin-01\n    Network type            : Infrastructure\n    Authentication          : WPA2-Personal\n    Encryption              : CCMP\n    BSSID 1                 : 11:22:33:44:55:66\n         Signal             : 91%\n\nSSID 2 : Cafe\n    Authentication          : Open\n    BSSID 1                 : 11:22:33:44:55:67\n         Signal             : 40%\n";
        let list = parse_netsh_networks(nets);
        assert_eq!(list[0], Network { ssid: "Penguin-01".into(), signal: 91, secure: true });
        assert_eq!(list[1], Network { ssid: "Cafe".into(), signal: 40, secure: false });
    }

    #[test]
    fn nmcli_parsing() {
        let out = "no:Penguin-01:88:WPA2\nyes:School\\:Main:70:WPA2 802.1X\nno::30:WPA2\nno:Penguin-01:60:WPA2\nno:Open Cafe:20:\n";
        let (cur, list) = parse_nmcli(out);
        assert_eq!(cur.as_deref(), Some("School:Main"));
        assert_eq!(list.len(), 3);
        assert_eq!(list[0].ssid, "Penguin-01");
        assert_eq!(list[0].signal, 88);
        assert!(!list[2].secure);
    }

    #[test]
    fn checks_and_profile() {
        assert!(valid_ssid("Penguin-01") && !valid_ssid("") && !valid_ssid("a\nb") && !valid_ssid(&"x".repeat(33)));
        assert!(valid_password("") && valid_password("penguins!") && !valid_password("short"));
        let xml = windows_profile("A&B <Penguin>", "p\"w<d>1234");
        assert!(xml.contains("<name>A&amp;B &lt;Penguin&gt;</name>"));
        assert!(xml.contains("<keyMaterial>p&quot;w&lt;d&gt;1234</keyMaterial>"));
        assert!(windows_profile("Open", "").contains("<authentication>open</authentication>"));
    }
}
