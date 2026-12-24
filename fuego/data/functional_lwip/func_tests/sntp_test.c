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

#include "lwip/apps/sntp.h"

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

	netif_set_link_up(&netif);
	netif_set_up(&netif);
	{
		ip_addr_t server;
		IP4_ADDR(&server, 118, 152, 218, 130);
		sntp_setoperatingmode(SNTP_OPMODE_LISTENONLY);
		sntp_setserver(0, &server);
	}
	sntp_init();
	sys_sem_signal(sem);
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
