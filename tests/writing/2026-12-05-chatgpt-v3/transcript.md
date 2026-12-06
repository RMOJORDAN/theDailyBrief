# Morning Brief — V3 independent writing test

**Saturday, December 5, 2026 (America/Chicago) · 1,358 spoken words · 47 turns · Not for production**

Prompt commit: `8f44b4fbf3b359133f5b290329d0b70c67ef22da`. Controlled comparison with the same four stories and nine source URLs as the initial ChatGPT writing test. No earlier episode memory available.

*JINGLE*

**Mark:** Good morning! It's Saturday, December fifth. Welcome to the Morning Brief. I'm Mark, here with Riya. We've got a security incident at a company you may never have heard of, and it's disrupting connections inside some of those AI assistants everyone is talking about.

**Riya:** Morning, Mark! Pipedream, a company that helps applications work together, has shut down its platform after an attacker obtained credentials used to access other services.

**Mark:** And here's the awkward part. You could be affected by this and have never even signed up for Pipedream.

**Riya:** Other companies use Pipedream to build connections inside their own products. Say your AI assistant can send a message for you. Some assistants rely on Pipedream to make that connection.

**Mark:** So I choose one assistant, but I'm also trusting a company behind it that I've probably never heard of. That's quite a guest list.

**Riya:** And look at how this unfolded. Pipedream says the attacker got into its development environment on Wednesday and obtained a copy of some code. It fixed that vulnerability the same day. On Thursday, the attacker was back through a different flaw.

**Mark:** Where this time?

**Riya:** The system that handles workspace invitations. The attacker joined some Pipedream workspaces and stole static API keys, credentials that software uses to authenticate with other services. Pipedream says the attacker also made requests to outside services on behalf of some end users.

**Mark:** Now they've got something more than access to a workspace. You can throw them out, but a stolen key may still work.

**Riya:** Until it's invalidated by the service that accepts it. Pipedream removed the access it knew about and began replacing credentials. When more suspicious attempts to get back in appeared on Friday, it took the platform offline.

**Mark:** Who's caught up in this?

**Riya:** Perplexity, the AI search company, has a product called Computer that can automate tasks across apps. Perplexity has disabled the connections that depend on Pipedream. It says attackers obtained a small number of its customers' access keys for Slack, the workplace messaging service.

**Mark:** Perplexity says its main AI services remain available. It's those integrations that are affected.

**Riya:** Tasklet, another AI automation service, is asking users to replace keys for apps connected through Pipedream. Pipedream is working with customers and other vendors to invalidate exposed credentials. It says the attack bears similarities to AI-assisted operations, without identifying a specific AI tool.

**Mark:** So the thing I'd want to know before I reconnect an assistant is, where else did my credentials go? It's hard to revoke access you didn't even realize you'd granted.

*STING*

**Riya:** Another company working behind the scenes has disclosed a security incident. Mixpanel is an analytics platform that helps businesses understand what visitors do inside their websites and apps. Some customers have been affected, and today we have more of the timeline.

**Mark:** So an app developer might use Mixpanel to figure out why people abandon the sign-up process. Most users wouldn't know it's there.

**Riya:** Right. The company says the problem came from a flaw in open-source software that its own web application uses. Its latest update puts the start of exploitation at November twenty-sixth, through a feature that handles media uploads. Four days later, Mixpanel spotted suspicious activity.

**Mark:** And Mixpanel says it dealt with the underlying flaw on December first. What do we know about what was exposed?

**Riya:** Not nearly as much. The cybersecurity news outlet BleepingComputer asked what the specific vulnerability was, how many customers were affected, and whether anyone stole data. Mixpanel didn't answer those questions. It says it's notifying customers where it has evidence of impact.

**Mark:** Here's what customers might notice, though. Mixpanel signed everybody out, changed internal credentials, and cut access for third-party apps that were connected through OAuth.

**Riya:** And there's a particularly interesting change for developers. Programs retrieving Mixpanel analytics used to be able to authenticate with a project API secret. Now they have to use a service account, an identity assigned to software rather than a person.

**Mark:** Imagine coming in on Monday and your reporting dashboard is empty, but your own application is running perfectly. That old authentication method no longer works.

**Riya:** Because it's a security measure, I'd use the new authentication method rather than try to recover the old access. And be careful with incident notifications. Mixpanel itself has warned about phishing.

**Mark:** Oh, that's the perfect time for a fake message saying you need to reset your password.

*STING*

**Mark:** GL.iNet, a company that makes routers and devices for remotely controlling computers, has released an update on its November breach. Here's something I didn't expect, Riya. The company says it was behind some of the suspicious remote connections from its customers' routers.

**Riya:** Wow. Let's separate those connections from the original attack. The breach involved GoodCloud, the company's service for managing devices over the internet.

**Mark:** So the trouble started with the remote management service, not necessarily a weakness in the individual router.

**Riya:** No. GL.iNet says there was a permissions mistake in the cloud messaging system. An unauthorized party could send commands through it to some connected routers and remote KVM devices. A KVM lets you see a computer's screen and control its keyboard and mouse from another location. The company found malicious software on some of these devices.

**Mark:** Which makes a strange connection in your network logs a very serious thing to see.

**Riya:** That's what security researchers and customers found. They saw reverse shells, where a device starts a connection that lets someone else issue commands to it. What we learned on Friday is that GL.iNet says some of those connections were actually part of its own investigation and repair work.

**Mark:** Oh! I'm sure a security team would have preferred a heads-up before that appeared in its logs.

**Riya:** The manufacturer acknowledges its communication was late. But its explanation applies only to connections matching particular times, ports and a destination address. BleepingComputer reports that GL.iNet hasn't explained how it initiated those connections or whether customers authorized them.

**Mark:** You can accept that the company was trying to fix a problem and still question how it went about doing it.

**Riya:** There's another wrinkle. On some KVM models the cloud services are turned on by default. You might never have linked your device to a cloud account, and it could still have connected to GoodCloud. The company hasn't yet determined the full device count or whether computers attached to affected KVMs were accessed.

**Mark:** For owners, the security notice has instructions for each model, including firmware updates and replacing potentially exposed credentials. If you suspect compromise, GL.iNet recommends reinstalling the official firmware without keeping the old settings. That's more than a routine update.

*STING*

**Riya:** And finally, the FBI, America's federal law enforcement agency, issued a cybersecurity advisory today about automated attacks. It describes AI systems speeding up stages of network intrusions, including reconnaissance and credential abuse.

**Mark:** What I like about its advice is that it isn't simply telling us to patch the biggest vulnerability on the list. It's asking us to look at combinations of smaller flaws that could lead to a critical system. A permissions error on one service might not look dramatic until you discover it puts a powerful account within reach.

**Riya:** And the attacker may be combining those steps faster than a human defender can respond. The FBI recommends automating certain containment actions, and limiting the lifetime and privileges of credentials issued to machines.

**Mark:** There's an interesting recommendation for people building their own AI assistants, too.

**Riya:** Yes. If your assistant reads an outside email or an invoice, the text in that document could contain hidden instructions. You don't want those instructions to be able to make your assistant send a payment or change an important setting. The FBI recommends requiring human validation before it can carry out sensitive actions.

**Mark:** Let it read the invoice. Don't let the invoice approve itself.

**Riya:** [chuckles] Precisely. Doing the paperwork and having authority to move money are different jobs.

**Mark:** And that brings us back to those app connections. When I give a service the power to act as me, who else gets that power along the way?

**Riya:** That's worth asking before you click connect.

*OUTRO*

**Mark:** That's our Morning Brief for today. Thank you for joining us. I'm Mark.

**Riya:** And I'm Riya. Enjoy your Saturday!

## Source links (not read aloud)

- [Pipedream: Outage incident report, December 4–5, 2026](https://status.pipedream.com/incidents/b0z0nrj3gdk9)
- [Perplexity: Third-party Computer connectors unavailable](https://status.perplexity.com/incidents/01M915PACNW98P5015NZ4NTQHE)
- [Perplexity: Slack integrations unavailable](https://status.perplexity.com/incidents/01M910J9KVFNZVQ1SESSS2VFZF)
- [Tasklet: Updates on Pipedream incident, December 4–5](https://trust.tasklet.ai/updates)
- [Mixpanel: Security Update, December 4 and 5](https://trust.mixpanel.com/updates)
- [BleepingComputer: Mixpanel discloses new security breach impacting customers](https://www.bleepingcomputer.com/news/security/mixpanel-discloses-new-security-breach-impacting-customers/)
- [GL.iNet: GoodCloud Security Incident: Timeline and Update](https://www.gl-inet.com/blogs/blog/goodcloud-security-incident-timeline-and-update-2026-12-04)
- [BleepingComputer: GL.iNet admits using reverse shells on routers during breach response](https://www.bleepingcomputer.com/news/security/glinet-admits-using-reverse-shells-on-routers-during-breach-response/)
- [FBI Internet Crime Complaint Center: Cyber Actors Use Super Intelligence to Automate Attacks Against US Government and Private Sector](https://www.ic3.gov/PSA/2026/PSA261205)
