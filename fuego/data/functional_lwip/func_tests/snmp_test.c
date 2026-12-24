#include <stdio.h>
#include <string.h>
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

#include "lwip/apps/snmp.h"
#include "lwip/apps/snmp_mib2.h"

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
	sys_sem_signal(sem);

}

void* tftp_open_handler(const char* fname, const char* mode, u8_t write)
{
	long fd = open(fname, write ? O_CREAT|O_RDWR : O_RDONLY, 0666);
	return (void*)fd;
}

void tftp_close_handler(void* handle)
{
	close((long)handle);
}

int tftp_read_handler(void* handle, void* buf, int bytes)
{
	int size = 0;
	size = (int)read((long)handle, buf, bytes);
	if(size < 0) {
		printf("read size: %d, bytes: %d\n", size, bytes);
		return -1;
	}
	char dump[20] = {'\0'};
	memcpy(dump, buf, sizeof(dump)-1);
	printf("buf: %s\n", dump);
	return size;
}

int tftp_write_handler(void* handle, struct pbuf* p)
{
	size_t size = 0;
	size = write((long)handle, p->payload, p->len);
	printf("write size: %d, p->len: %d\n", (int)size, p->len);
	if(size < 0) {
		printf("write size: %d, p->len: %d\n", (int)size, p->len);
		return -1;
	}

	return 0;
}

int main() {
	sys_sem_t sem;
	static ip_addr_t trap_addr;
	static unsigned char trap_flag;
	u8_t syscontact_str[255];
	u8_t syscontact_len = 0;
	u8_t syslocation_str[255];
	u8_t syslocation_len = 0;
	/* enable == 1, disable == 2 */
	u8_t snmpauthentraps_set = 2;

	if (sys_sem_new(&sem, 0) != ERR_OK) {
		LWIP_ASSERT("failed to create semaphore", 0);
	}
	tcpip_init(tcpip_init_done, &sem);

	IP4_ADDR(&trap_addr, 192, 168, 1, 3);
	snmp_trap_dst_ip_set(0, &trap_addr);
	snmp_trap_dst_enable(0, trap_flag);
	snmp_init();

	while (1) {
		sleep(1);
	};

	return 0;
}
