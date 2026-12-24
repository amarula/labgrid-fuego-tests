#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include "lwip/init.h"
#include "lwip/sys.h"
#include "lwip/mem.h"
#include "lwip/memp.h"
#include "lwip/pbuf.h"
#include "lwip/tcp.h"
#include "lwip/tcpip.h"
#include "lwip/netif.h"
#include "lwip/stats.h"

#include "lwip/apps/mdns.h"

#include "netif/tapif.h"

#define TAP						1
#define TUN						2
#define UNIX_C					3
#define UNIX_S					4
#define ETHERNET				5

#ifndef INTERFACE
#define INTERFACE				TAP
#endif

struct netif netif;
static void srv_txt(struct mdns_service *service, void *txt_userdata);

static void tcpip_init_done(void *arg) {
	ip_addr_t ipaddr, netmask, gateway;
	sys_sem_t *sem;
	sem = arg;

	/*
	 CHANGE THESE to suit your own network configuration:
	 */
	IP4_ADDR(&ipaddr, 192, 168, 1, 3);
	IP4_ADDR(&gateway, 192, 168, 1, 1);
	IP4_ADDR(&netmask, 255, 255, 255, 0);

#if INTERFACE==TAP
	netif_set_default(
			netif_add(&netif, &ipaddr, &netmask, &gateway, NULL, tapif_init,
					tcpip_input));
#endif

	// mdns
	mdns_resp_init();
	mdns_resp_add_netif(&netif, "MDNS-TEST-S");
	mdns_resp_add_service(&netif, "myweb", "_http",
		DNSSD_PROTO_UDP, 5353, srv_txt, NULL);

	netif_set_link_up(&netif);
	netif_set_up(&netif);
	sys_sem_signal(sem);

}

static void srv_txt(struct mdns_service *service, void *txt_userdata)
{
	int res = ERR_OK;
	res = mdns_resp_add_service_txtitem(service, "path=/", 6);
	LWIP_ERROR("mdns add service txt failed\n", (res == ERR_OK), return);
}

int main() {
	sys_sem_t sem;

	if (sys_sem_new(&sem, 0) != ERR_OK) {
		LWIP_ASSERT("failed to create semaphore", 0);
	}
	tcpip_init(tcpip_init_done, &sem);

	while (1) {
		sleep(1);
	};

	return 0;
}
