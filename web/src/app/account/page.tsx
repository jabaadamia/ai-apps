import type { Metadata } from "next";
import { AccountClient } from "@/components/account/account-client";
import { SiteFooter } from "@/components/site-footer";
import { TopBar } from "@/components/top-bar";

export const metadata: Metadata = {
  title: "Account · MockMate",
  description: "Manage your MockMate profile, saved practice overview, and account settings.",
};

export default function AccountPage() {
  return (
    <>
      <TopBar active="account" />
      <AccountClient />
      <SiteFooter />
    </>
  );
}
