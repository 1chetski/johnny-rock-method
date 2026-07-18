import { Instagram, Youtube, Mail } from "lucide-react"

export function Footer() {
  const currentYear = new Date().getFullYear()

  const footerLinks = {
    training: [
      { label: "Classes", href: "#classes" },
      { label: "Method", href: "#method" },
      { label: "Membership", href: "#membership" },
      { label: "Gift Cards", href: "#" },
    ],
    support: [
      { label: "FAQ", href: "#" },
      { label: "Contact", href: "#" },
      { label: "App Support", href: "#" },
      { label: "Accessibility", href: "#" },
    ],
    legal: [
      { label: "Privacy Policy", href: "#" },
      { label: "Terms of Service", href: "#" },
      { label: "Cookie Policy", href: "#" },
    ],
  }

  const socialLinks = [
    { icon: Instagram, href: "#", label: "Instagram" },
    { icon: Youtube, href: "#", label: "YouTube" },
    { icon: Mail, href: "#", label: "Email" },
  ]

  return (
    <footer className="relative py-16 md:py-24 px-6 border-t border-primary/25">
      <div className="max-w-7xl mx-auto">
        <div className="grid md:grid-cols-2 lg:grid-cols-5 gap-12 mb-16">
          {/* Brand */}
          <div className="lg:col-span-2">
            <a href="#" className="inline-block uppercase tracking-[0.42em] text-sm text-accent font-sans mb-6">
              Johnny Fitness
            </a>
            <p className="font-sans text-sm text-foreground/70 leading-6 max-w-sm mb-6">
              Premium online fitness training bringing 30 years of expertise to your home. Move with purpose, age with strength.
            </p>
            <div className="flex gap-4">
              {socialLinks.map((social) => (
                <a
                  key={social.label}
                  href={social.href}
                  className="w-10 h-10 rounded-full border border-primary/25 flex items-center justify-center text-foreground/60 hover:text-primary hover:border-primary/50 transition-colors"
                  aria-label={social.label}
                >
                  <social.icon className="w-4 h-4" />
                </a>
              ))}
            </div>
          </div>

          {/* Training Links */}
          <div>
            <h4 className="font-sans text-xs uppercase tracking-[0.2em] text-accent mb-6">
              Training
            </h4>
            <ul className="space-y-3">
              {footerLinks.training.map((link) => (
                <li key={link.label}>
                  <a 
                    href={link.href}
                    className="font-sans text-sm text-foreground/70 hover:text-accent transition-colors"
                  >
                    {link.label}
                  </a>
                </li>
              ))}
            </ul>
          </div>

          {/* Support Links */}
          <div>
            <h4 className="font-sans text-xs uppercase tracking-[0.2em] text-accent mb-6">
              Support
            </h4>
            <ul className="space-y-3">
              {footerLinks.support.map((link) => (
                <li key={link.label}>
                  <a 
                    href={link.href}
                    className="font-sans text-sm text-foreground/70 hover:text-accent transition-colors"
                  >
                    {link.label}
                  </a>
                </li>
              ))}
            </ul>
          </div>

          {/* Legal Links */}
          <div>
            <h4 className="font-sans text-xs uppercase tracking-[0.2em] text-accent mb-6">
              Legal
            </h4>
            <ul className="space-y-3">
              {footerLinks.legal.map((link) => (
                <li key={link.label}>
                  <a 
                    href={link.href}
                    className="font-sans text-sm text-foreground/70 hover:text-accent transition-colors"
                  >
                    {link.label}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Bottom bar */}
        <div className="pt-8 border-t border-primary/15 flex flex-col md:flex-row justify-between items-center gap-4">
          <p className="font-sans text-xs text-foreground/50">
            &copy; {currentYear} Johnny Fitness. All rights reserved.
          </p>
          <p className="font-sans text-xs text-foreground/50">
            Designed with care for those who value movement.
          </p>
        </div>
      </div>
    </footer>
  )
}
